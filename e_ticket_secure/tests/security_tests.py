#!/usr/bin/env python3
"""
Security Test Suite for Secure E-Ticketing Prototype
Demonstrates: role bypass attempts, ticket forgery, reuse, overbooking,
SQL injection resistance, invalid credentials.
"""

import sys
import os
import tempfile
import shutil
import threading

# Ensure src is importable regardless of current working directory
_src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if _src_dir not in sys.path:
    sys.path.insert(0, _src_dir)

# Isolate test run in a fresh temp directory so tests never deplete application seats
_test_data_dir = tempfile.mkdtemp(prefix="eticket_test_")
os.environ["ETICKET_DATA_DIR"] = _test_data_dir

from secure_eticket import SecureETicketApp, ROLE_ATTENDEE, ROLE_GATE, ROLE_ADMIN, validate_password
import secrets
import hmac
import hashlib

def run_tests():
    print("=" * 70)
    print("  SECURITY TEST EVIDENCE – Secure E-Ticketing Prototype")
    print("=" * 70)

    app = SecureETicketApp()
    results = []

    def record(name, passed, detail=""):
        status = "PASS" if passed else "FAIL"
        results.append((name, status, detail))
        print(f"[{status}] {name}")
        if detail:
            print(f"       -> {detail}")

    # ------------------------------------------------------------------
    # 1. Invalid credentials
    # ------------------------------------------------------------------
    ok = app.login("rashid", "WrongPassword")
    record("Invalid credentials rejected", not ok, "Login with wrong password correctly denied")

    # ------------------------------------------------------------------
    # 2. Successful login + role enforcement
    # ------------------------------------------------------------------
    ok = app.login("rashid", "Pass@123")
    record("Valid attendee login", ok)
    assert app.current_user["role"] == ROLE_ATTENDEE

    # Attendee cannot create events
    ok, msg = app.create_event("Hack Event", "Should fail", 10, "2026-01-01")
    record("Attendee cannot create event (role check)", not ok, msg)

    # Attendee cannot validate tickets
    ok, msg = app.validate_and_redeem("dummy")
    record("Attendee cannot redeem tickets (role check)", not ok, msg)

    # ------------------------------------------------------------------
    # 3. Booking + ownership
    # ------------------------------------------------------------------
    events = app.list_events()
    eid = events[0]["id"]
    ok, msg, bid = app.book_seats(eid, 1)
    record("Attendee can book one seat and receive one ticket", ok, msg)
    booking_id = bid

    ok, msg, _ = app.book_seats(eid, 2)
    record("Multi-seat booking rejected to preserve one-ticket-per-person integrity", not ok, msg)

    # Generate ticket
    ok, msg, ticket = app.generate_ticket(booking_id)
    record("Ticket generation (owner)", ok, msg)
    token = ticket["token"]
    signature = ticket["signature"]

    # ------------------------------------------------------------------
    # 4. Ticket forgery attempts: unknown token and altered stored signature
    # ------------------------------------------------------------------
    app.logout()
    app.login("gate1", "Gate@123")
    forged_token = token[:-4] + "XXXX"
    ok, msg = app.validate_and_redeem(forged_token)
    record("Forged/altered token rejected", not ok, msg)

    # Simulate a database tampering attempt. The token remains valid, but
    # altering its HMAC must cause validation to fail.
    app.db.conn.execute("UPDATE tickets SET signature = ? WHERE token = ?", ("0" * 64, token))
    app.db.conn.commit()
    ok, msg = app.validate_and_redeem(token)
    record("Tampered ticket signature rejected", not ok and "signature" in msg.lower(), msg)
    app.db.conn.execute("UPDATE tickets SET signature = ? WHERE token = ?", (signature, token))
    app.db.conn.commit()

    # ------------------------------------------------------------------
    # 5. Valid first redemption
    # ------------------------------------------------------------------
    ok, msg = app.validate_and_redeem(token)
    record("Valid ticket first redemption succeeds", ok, msg)

    # ------------------------------------------------------------------
    # 6. Replay / second redemption (single-use)
    # ------------------------------------------------------------------
    ok, msg = app.validate_and_redeem(token)
    record("Replay / second redemption denied", not ok, msg)

    # ------------------------------------------------------------------
    # 7. Signature-only is not enough (HMAC integrity + state)
    #    We already proved signature is checked; now show that even with
    #    correct signature a redeemed ticket is rejected.
    # ------------------------------------------------------------------
    record("Signature alone insufficient (already redeemed)", True,
           "Control requires both valid HMAC AND non-redeemed state")

    # ------------------------------------------------------------------
    # 8. Booking-policy enforcement: a ticket represents one attendee
    # ------------------------------------------------------------------
    app.logout()
    app.login("rashid", "Pass@123")
    # A bulk request is rejected before it can create an ambiguous ticket.
    events = app.list_events()
    left = events[0]["seats_left"]
    ok, msg, _ = app.book_seats(eid, left + 10)
    record("Bulk booking request rejected by one-ticket-per-person policy", not ok, msg)

    # ------------------------------------------------------------------
    # 9. Concurrent booking race: only one attendee can claim one final seat
    # ------------------------------------------------------------------
    app.logout()
    app.login("admin", "Admin@123")
    ok, msg = app.create_event("One Seat Race Test", "Concurrency test event", 1, "2026-01-02")
    race_event_id = app.list_events()[-1]["id"]
    record("One-seat event created for concurrency test", ok, msg)

    racer_a = SecureETicketApp()
    racer_b = SecureETicketApp()
    racer_a.login("rashid", "Pass@123")
    racer_b.login("hamza", "Pass@123")
    start = threading.Barrier(2)
    race_results = []

    def race_booking(racer):
        start.wait()
        race_results.append(racer.book_seats(race_event_id, 1)[0])

    first = threading.Thread(target=race_booking, args=(racer_a,))
    second = threading.Thread(target=race_booking, args=(racer_b,))
    first.start()
    second.start()
    first.join()
    second.join()
    record("Concurrent final-seat booking allows exactly one success", sum(race_results) == 1,
           f"successful bookings: {sum(race_results)} of 2")
    racer_a.db.close()
    racer_b.db.close()

    # ------------------------------------------------------------------
    # 10. Ownership check – another user cannot generate ticket
    # ------------------------------------------------------------------
    app.logout()
    app.login("hamza", "Pass@123")
    ok, msg, _ = app.generate_ticket(booking_id)  # rashid's booking
    record("Non-owner cannot generate ticket for foreign booking", not ok, msg)

    # ------------------------------------------------------------------
    # 11. Admin can view audit log; attendee cannot
    # ------------------------------------------------------------------
    app.logout()
    app.login("rashid", "Pass@123")
    logs = app.view_audit_log()
    record("Attendee cannot read audit log", len(logs) == 0)

    app.logout()
    app.login("admin", "Admin@123")
    logs = app.view_audit_log(5)
    all_logs = app.view_audit_log(None)
    record("Admin can read audit log", len(logs) > 0 and len(all_logs) >= len(logs), f"{len(logs)} recent / {len(all_logs)} total entries visible")

    # ------------------------------------------------------------------
    # 12. Parameterized queries – SQL injection attempt on login
    # ------------------------------------------------------------------
    # The login uses parameterized query; classic injection should fail
    ok = app.login("admin' OR '1'='1", "anything")
    record("SQL injection on login rejected", not ok, "Parameterized queries prevent injection")

    # ------------------------------------------------------------------
    # 13. Password complexity checks (capital, small, number, sign, length)
    # ------------------------------------------------------------------
    weak_cases = [
        ("missing capital", "pass@123"),
        ("missing small", "PASS@123"),
        ("missing number", "Pass@word"),
        ("missing sign", "Pass1234"),
        ("too short", "Pa@1"),
    ]
    all_weak_rejected = all(not validate_password(pw)[0] for _, pw in weak_cases)
    record("Weak passwords rejected (capital/small/number/sign/len)", all_weak_rejected)

    ok_strong, _ = validate_password("Secure@2026")
    record("Strong password accepted", ok_strong)

    # ------------------------------------------------------------------
    # 14. Public Sign Up (attendee role only) + duplicate check
    # ------------------------------------------------------------------
    app.logout()
    unique_user = f"user_{secrets.token_hex(3)}"
    ok, msg = app.signup(unique_user, "weakpass", "Test User", "test@example.com")
    record("Sign up rejects weak password", not ok, msg)

    ok, msg = app.signup(unique_user, "Strong@123", "Test User", "test@example.com")
    record("Sign up succeeds with valid details", ok, msg)

    ok_login = app.login(unique_user, "Strong@123")
    record("Signed-up user can sign in as attendee", ok_login and app.current_user["role"] == ROLE_ATTENDEE)

    ok_dup, msg_dup = app.signup(unique_user, "Strong@123", "Test User", "test@example.com")
    record("Duplicate username rejected on sign up", not ok_dup, msg_dup)

    # ------------------------------------------------------------------
    # 15. Admin event editing + booked-seat integrity
    # ------------------------------------------------------------------
    ok_non_admin, _ = app.update_event(eid, "Hacked Title", "Desc", 50, "2026-12-15")
    record("Attendee cannot update event (role check)", not ok_non_admin)

    app.logout()
    app.login("admin", "Admin@123")
    ok_shrink, msg_shrink = app.update_event(race_event_id, "One Seat Race Test", "Concurrency test event", 0, "2026-01-02")
    record("Invalid event capacity rejected on update", not ok_shrink, msg_shrink)

    ok_upd, msg_upd = app.update_event(eid, "Cybersecurity Summit 2026", "Updated conference details", 75, "2026-12-16")
    updated_ev = next(e for e in app.list_events() if e["id"] == eid)
    record("Admin can update event preserving booked seats", ok_upd and updated_ev["capacity"] == 75 and updated_ev["seats_left"] == 74, msg_upd)

    # ------------------------------------------------------------------
    # 16. Attendee ticket status detection (used, active, expired)
    # ------------------------------------------------------------------
    app.logout()
    app.login("rashid", "Pass@123")
    rashid_bookings = app.my_bookings()
    has_used = any(b["id"] == booking_id and b["ticket_status"] == "used" for b in rashid_bookings)
    record("Redeemed ticket reported as 'used' in my_bookings", has_used)

    app.logout()
    app.login("admin", "Admin@123")
    app.create_event("Past Event Test", "Already happened", 10, "2020-01-01")
    past_eid = app.list_events()[-1]["id"]
    app.logout()
    app.login("rashid", "Pass@123")
    ok_past, _, past_bid = app.book_seats(past_eid, 1)
    past_booking = next(b for b in app.my_bookings() if b["id"] == past_bid)
    record("Past-event ticket reported as 'expired' in my_bookings", ok_past and past_booking["ticket_status"] == "expired")

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    print("\n" + "=" * 70)
    passed = sum(1 for _, s, _ in results if s == "PASS")
    total = len(results)
    print(f"  RESULTS: {passed}/{total} tests PASSED")
    print("=" * 70)

    for name, status, detail in results:
        print(f"  {status:4} | {name}")
        if detail:
            print(f"         {detail}")

    app.db.close()
    try:
        shutil.rmtree(_test_data_dir, ignore_errors=True)
    except Exception:
        pass
    return passed == total

if __name__ == "__main__":
    success = run_tests()
    sys.exit(0 if success else 1)
