import unittest

import app as app_module
from app import app, process_bookings

B = {"bookingId": "B", "guestName": "Asha Mehta", "hotelName": "Pine View Hotel",
     "checkIn": "2026-12-10", "checkOut": "2026-12-12", "roomType": "Deluxe Double",
     "roomCount": 1, "amountRupees": 3000}
C = {"bookingId": "C", "guestName": "Rohan Shah", "hotelName": "Lake View Hotel",
     "checkIn": "2026-12-14", "checkOut": "2026-12-15", "roomType": "Standard Double",
     "roomCount": 1, "amountRupees": 0}


def booking(**overrides):
    return {**B, **overrides}


class SampleScenario(unittest.TestCase):
    def test_two_runs(self):
        statuses, vouchers = process_bookings([B, C], {})
        self.assertEqual(statuses, ["CREATED", "INVALID"])
        self.assertEqual(vouchers, {"B": B})

        statuses2, vouchers2 = process_bookings([B], vouchers)
        self.assertEqual(statuses2, ["DUPLICATE"])
        self.assertEqual(vouchers2, {"B": B})


class Validation(unittest.TestCase):
    def check(self, b, expected):
        self.assertEqual(process_bookings([b], {})[0], [expected])

    def test_blank_or_missing_id(self):
        self.check(booking(bookingId="   "), "INVALID")
        self.check(booking(bookingId=""), "INVALID")
        self.check(booking(bookingId=None), "INVALID")
        b = dict(B); del b["bookingId"]
        self.check(b, "INVALID")

    def test_bad_amounts(self):
        for amount in [0, -1, -5, "3000", "0", 3000.5, 3000.0, True, False, None]:
            with self.subTest(amount=amount):
                self.check(booking(amountRupees=amount), "INVALID")

    def test_missing_amount(self):
        b = dict(B); del b["amountRupees"]
        self.check(b, "INVALID")

    def test_valid(self):
        self.check(booking(amountRupees=1), "CREATED")


class Duplicates(unittest.TestCase):
    def test_trimmed_id_is_duplicate(self):
        _, saved = process_bookings([B], {})
        statuses, _ = process_bookings([booking(bookingId="  B  ")], saved)
        self.assertEqual(statuses, ["DUPLICATE"])

    def test_case_sensitive(self):
        _, saved = process_bookings([B], {})
        statuses, saved = process_bookings([booking(bookingId="b")], saved)
        self.assertEqual(statuses, ["CREATED"])
        self.assertEqual(set(saved), {"B", "b"})

    def test_same_id_different_amount_is_duplicate(self):
        _, saved = process_bookings([B], {})
        statuses, after = process_bookings([booking(amountRupees=5000)], saved)
        self.assertEqual(statuses, ["DUPLICATE"])
        self.assertEqual(after, {"B": B})  # original voucher kept

    def test_no_overwrite(self):
        _, saved = process_bookings([B], {})
        _, saved = process_bookings([booking(guestName="Someone Else")], saved)
        self.assertEqual(saved["B"]["guestName"], "Asha Mehta")

    def test_text_amount_is_not_remembered(self):
        statuses, saved = process_bookings([booking(amountRupees="3000"), B], {})
        self.assertEqual(statuses, ["INVALID", "CREATED"])
        self.assertEqual(saved, {"B": B})

    def test_stores_trimmed_id_and_does_not_mutate_input(self):
        original = {}
        _, saved = process_bookings([booking(bookingId=" B ")], original)
        self.assertEqual(original, {})
        self.assertEqual(saved["B"]["bookingId"], "B")


class IntentionalBug(unittest.TestCase):
    """An amount of 0 or less is rejected but still reserves its ID."""

    def test_zero_blocks_later_valid_booking(self):
        statuses, saved = process_bookings([booking(amountRupees=0), B, B], {})
        self.assertEqual(statuses, ["INVALID", "DUPLICATE", "DUPLICATE"])
        self.assertEqual(saved, {})  # nothing was ever saved

    def test_negative_blocks_later_valid_booking(self):
        statuses, saved = process_bookings([booking(amountRupees=-1), B], {})
        self.assertEqual(statuses, ["INVALID", "DUPLICATE"])
        self.assertEqual(saved, {})


class Api(unittest.TestCase):
    def setUp(self):
        # every test starts with nothing saved and nothing remembered
        app_module.VOUCHERS = {}
        app_module.SEEN = {}
        self.client = app.test_client()

    def post(self, body):
        r = self.client.post("/api/bookings", json=body)
        return r.status_code, r.get_json()

    def test_sample_scenario(self):
        self.assertEqual(self.post(B), (201, {"status": "CREATED"}))
        self.assertEqual(self.post(C), (400, {"status": "INVALID"}))
        self.assertEqual(self.post(B), (200, {"status": "DUPLICATE"}))
        self.assertEqual(app_module.VOUCHERS, {"B": B})

    def test_different_amount_is_400_duplicate_and_keeps_original(self):
        self.post(B)
        self.assertEqual(self.post(booking(amountRupees=5000)), (400, {"status": "DUPLICATE"}))
        self.assertEqual(app_module.VOUCHERS, {"B": B})

    def test_bug_b_at_zero_then_3000(self):
        self.assertEqual(self.post(booking(amountRupees=0)), (400, {"status": "INVALID"}))
        self.assertEqual(app_module.VOUCHERS, {})
        self.assertEqual(app_module.SEEN, {"B": 0})  # ID remembered anyway
        self.assertEqual(self.post(B), (400, {"status": "DUPLICATE"}))
        self.assertEqual(self.post(B), (400, {"status": "DUPLICATE"}))
        self.assertEqual(app_module.VOUCHERS, {})  # B can never be saved

    def test_invalid_amounts_are_400(self):
        for amount in ["3000", 12.5, True, None, 0, -1]:
            with self.subTest(amount=amount):
                self.assertEqual(self.post(booking(bookingId=f"X{amount}", amountRupees=amount))[0], 400)

    def test_non_json_body_is_400(self):
        r = self.client.post("/api/bookings", data="not json", content_type="text/plain")
        self.assertEqual((r.status_code, r.get_json()), (400, {"status": "INVALID"}))
        self.assertEqual(self.post([B])[0], 400)  # an array is not a booking


if __name__ == "__main__":
    unittest.main()
