# Booking rules

## Events
- Anyone logged in can create an event. It must start in the future.
- Only the organiser can edit an event or see its sales.
- A price change does not affect existing bookings.

## Holds
- A seat can have only one active hold or booking.
- A hold lasts 5 minutes. After that the seat is free again.
- A user can have at most 6 active seats per event.
- The server calculates the price.

## Payments
- Payments are simulated. No real money moves.
- Only the booking owner can pay, before the hold expires and the event starts.
- Repeating a payment with the same Idempotency-Key must not charge twice.

## Cancellation
- Users can see and cancel only their own bookings.
- Bookings cannot be cancelled after the event starts.
- A paid booking gets a full refund if cancelled at least 24 hours before the event.
- After that it can still be cancelled, with no refund.
- A booking can be refunded only once.

## Also
- An event that has started cannot be edited.
- An event can start at most 10 years from now.
