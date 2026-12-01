import copy
import threading

from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

# Server state lives in memory for as long as the server runs (no database).
VOUCHERS = {}  # bookingId -> full booking, valid bookings only
SEEN = {}      # bookingId -> amount of the first request remembered for that ID
_lock = threading.Lock()


def apply_booking(booking, vouchers, seen):
    """Handle one booking, updating vouchers and seen in place.

    Returns (status, http_code).

    INTENTIONAL BUG: an amount of 0 or less is rejected, but its ID is still
    remembered in `seen`. A later request for that ID with a valid amount is
    then refused as a duplicate, even though nothing was ever saved.
    """
    if not isinstance(booking, dict):
        return "INVALID", 400

    raw_id = booking.get("bookingId")
    booking_id = raw_id.strip() if isinstance(raw_id, str) else ""
    if not booking_id:
        return "INVALID", 400

    amount = booking.get("amountRupees")
    # Must be a whole number: bool is a subclass of int, so `type(...) is int`
    # also rejects true/false. Text, fractions and None are rejected here too
    # and are NOT remembered.
    if type(amount) is not int:
        return "INVALID", 400

    # The ID is checked before the amount is validated (part of the bug).
    if booking_id in seen:
        if seen[booking_id] == amount:
            return "DUPLICATE", 200
        return "DUPLICATE", 400

    if amount <= 0:
        seen[booking_id] = amount  # BUG: ID remembered although rejected
        return "INVALID", 400

    vouchers[booking_id] = {**booking, "bookingId": booking_id}
    seen[booking_id] = amount
    return "CREATED", 201


def process_bookings(bookings, saved_vouchers, seen=None):
    """Return (statuses, updated_vouchers) for a list of bookings.

    Inputs are not modified. Pass `seen` to carry over IDs remembered from
    rejected requests; saved vouchers always count as seen.
    """
    vouchers = copy.deepcopy(saved_vouchers or {})
    seen = dict(seen or {})
    for booking_id, voucher in vouchers.items():
        seen.setdefault(booking_id, voucher.get("amountRupees"))

    statuses = [apply_booking(b, vouchers, seen)[0] for b in bookings]
    return statuses, vouchers


@app.route("/")
def home():
    return render_template("hostel_booking.html")


@app.route("/api/bookings", methods=["POST"])
def create_booking():
    """One booking per request. Responds with only its status."""
    booking = request.get_json(silent=True)
    with _lock:
        status, code = apply_booking(booking, VOUCHERS, SEEN)
    return jsonify(status=status), code


if __name__ == "__main__":
    app.run(debug=True)
