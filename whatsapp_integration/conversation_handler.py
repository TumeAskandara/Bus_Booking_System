# -*- coding: utf-8 -*-
"""
WhatsApp Conversation Handler for Meta Cloud API
Handles all incoming messages including interactive button/list responses
NO SEAT SELECTION - Auto-assigns 1 seat per booking
"""
from bookings.models import Customer, Route, Trip, Booking, Parcel, Seat
from .whatsapp_service import (
    send_welcome_menu, 
    send_route_menu,
    send_date_time_selection_buttons,
    send_service_class_buttons,
    send_text_message,
    send_booking_confirmation,
    send_booking_confirmation_buttons,
)
from django.utils import timezone
from datetime import datetime, timedelta
import logging
import json

logger = logging.getLogger(__name__)

# Store conversation state (in production, use Redis or database)
conversation_state = {}


def handle_incoming_message(webhook_data):
    """Process incoming WhatsApp message from Meta webhook"""
    try:
        # Log the raw webhook data for debugging
        logger.info("="*50)
        logger.info("RAW WEBHOOK DATA:")
        logger.info(json.dumps(webhook_data, indent=2))
        logger.info("="*50)
        
        # Extract message data from Meta's webhook structure
        if webhook_data.get('object') != 'whatsapp_business_account':
            logger.warning("Not a WhatsApp webhook")
            return True
        
        entry = webhook_data.get('entry', [{}])[0]
        changes = entry.get('changes', [{}])[0]
        value = changes.get('value', {})
        
        messages = value.get('messages', [])
        if not messages:
            logger.info("No messages in webhook data")
            return True
        
        message = messages[0]
        from_number = message.get('from', '').replace('whatsapp:', '').replace('+', '')
        message_type = message.get('type')
        
        logger.info(f"=== Processing message from {from_number} ===")
        logger.info(f"Message type: {message_type}")
        print(f"From: {from_number}")
        print(f"Type: {message_type}")
        
        # Extract message body based on type
        message_body = ''
        
        if message_type == 'text':
            message_body = message.get('text', {}).get('body', '').strip()
            logger.info(f"Text message: {message_body}")
            print(f"Text: {message_body}")
            
        elif message_type == 'interactive':
            # This is the KEY fix - properly extract interactive responses
            interactive = message.get('interactive', {})
            interactive_type = interactive.get('type')
            
            if interactive_type == 'button_reply':
                # Button was clicked
                button_reply = interactive.get('button_reply', {})
                message_body = button_reply.get('id', '')
                button_title = button_reply.get('title', '')
                logger.info(f"Button clicked: ID={message_body}, Title={button_title}")
                print(f"Button: {message_body}")
                
            elif interactive_type == 'list_reply':
                # List item was selected
                list_reply = interactive.get('list_reply', {})
                message_body = list_reply.get('id', '')
                list_title = list_reply.get('title', '')
                logger.info(f"List item selected: ID={message_body}, Title={list_title}")
                print(f"List: {message_body}")
        else:
            logger.info(f"Unhandled message type: {message_type}")
            return True
        
        if not message_body:
            logger.warning("Empty message body!")
            print("Empty message body - sending welcome menu")
            send_welcome_menu(from_number)
            return True
        
        # Get or create customer
        customer, created = Customer.objects.get_or_create(
            phone_number=from_number,
            defaults={'full_name': 'WhatsApp User'}
        )
        
        if created:
            logger.info(f"Created new customer: {from_number}")
        
        # Get conversation state
        state = conversation_state.get(from_number, {})
        current_step = state.get('step', 'START')
        
        logger.info(f"Current step: {current_step}")
        logger.info(f"Message body: {message_body}")
        
        # ============================================================
        # MESSAGE ROUTING - ORDER MATTERS!
        # ============================================================
        
        # 1. Start/Menu commands (highest priority)
        if message_body.lower() in ['hi', 'hello', 'menu', 'start']:
            handle_start(from_number, customer)
            return True
        
        # 2. Main menu selections (from list)
        if message_body == 'book_ticket':
            logger.info("User selected: Book Ticket")
            handle_book_ticket(from_number, customer)
            return True
        
        if message_body == 'track_parcel':
            logger.info("User selected: Track Parcel")
            send_text_message(from_number, "📦 Please enter your parcel tracking number:")
            update_conversation_state(from_number, 'TRACK_PARCEL', {})
            return True
        
        if message_body == 'my_bookings':
            logger.info("User selected: My Bookings")
            handle_view_bookings(from_number, customer)
            return True
        
        if message_body == 'loyalty_points':
            logger.info("User selected: Loyalty Points")
            handle_loyalty_check(from_number, customer)
            return True
        
        if message_body == 'help':
            logger.info("User selected: Help")
            handle_help(from_number)
            return True
        
        # 3. Route selection (from list - format: route_1, route_2, etc.)
        if message_body.startswith('route_'):
            logger.info(f"User selected route: {message_body}")
            handle_route_selection(from_number, customer, message_body, state)
            return True
        
        # 4. Date and time selection (format: datetime_today_morning_1, etc.)
        if message_body.startswith('datetime_'):
            logger.info(f"User selected date/time: {message_body}")
            handle_datetime_selection(from_number, customer, message_body, state)
            return True
        
        # 5. Service class selection (from buttons - format: economy_1, regular_1, vip_1)
        if message_body.startswith(('economy_', 'regular_', 'vip_')):
            logger.info(f"User selected class: {message_body}")
            handle_class_selection_and_book(from_number, customer, message_body, state)
            return True
        
        # 6. Booking confirmation buttons (confirm_booking / cancel_booking)
        if message_body == 'confirm_booking':
            logger.info("User clicked CONFIRM button")
            handle_booking_confirmation(from_number, customer, 'YES', state)
            return True
        
        if message_body == 'cancel_booking':
            logger.info("User clicked CANCEL button")
            handle_booking_confirmation(from_number, customer, 'NO', state)
            return True
        
        # 7. State-based handlers (context-dependent)
        if current_step == 'CONFIRM_BOOKING':
            # Legacy text confirmation (keep for backwards compatibility)
            if message_body.upper() in ['YES', 'Y', 'NO', 'N', 'CONFIRM', 'CANCEL']:
                logger.info("Handling booking confirmation (text fallback)")
                handle_booking_confirmation(from_number, customer, message_body, state)
                return True
        
        if current_step == 'TRACK_PARCEL':
            logger.info("Handling parcel tracking")
            handle_parcel_tracking(from_number, customer, message_body)
            return True
        
        # 8. Fallback - unrecognized input
        logger.warning(f"Unhandled message: step={current_step}, message={message_body}")
        send_text_message(from_number, "Sorry, I didn't understand that. Type 'menu' to see options.")
        return True
        
    except Exception as e:
        logger.error(f"Error handling message: {str(e)}", exc_info=True)
        print(f"ERROR: {str(e)}")
        try:
            send_text_message(from_number, "Sorry, something went wrong. Please type 'menu' to start again.")
        except:
            pass
        return False


def handle_start(phone_number, customer):
    """Handle initial contact - send main menu"""
    logger.info(f"Sending welcome menu to {phone_number}")
    print(f"Sending welcome menu to {phone_number}")
    result = send_welcome_menu(phone_number)
    logger.info(f"Send result: {result}")
    update_conversation_state(phone_number, 'MAIN_MENU', {})


def handle_book_ticket(phone_number, customer):
    """Start ticket booking flow - show routes"""
    logger.info(f"Sending route menu to {phone_number}")
    result = send_route_menu(phone_number)
    logger.info(f"Route menu send result: {result}")
    update_conversation_state(phone_number, 'SELECT_ROUTE', {})


def handle_route_selection(phone_number, customer, route_id_str, state):
    """Handle route selection from list"""
    try:
        # Extract route ID (format: route_1, route_2, etc.)
        route_id = int(route_id_str.replace('route_', ''))
        logger.info(f"Route ID extracted: {route_id}")
        
        route = Route.objects.get(id=route_id)
        logger.info(f"Found route: {route.origin} to {route.destination}")
        
        # Send date+time selection buttons immediately
        send_date_time_selection_buttons(phone_number, route)
        
        # Update state with route_id
        new_state = {'route_id': route.id}
        update_conversation_state(phone_number, 'SELECT_DATE_TIME', new_state)
        
    except Route.DoesNotExist:
        logger.error(f"Route not found: {route_id_str}")
        send_text_message(phone_number, "Sorry, that route is not available. Please try again.")
    except Exception as e:
        logger.error(f"Error in route selection: {str(e)}", exc_info=True)
        send_text_message(phone_number, "An error occurred. Please type 'menu' to start again.")


def handle_datetime_selection(phone_number, customer, datetime_str, state):
    """Handle combined date and time selection"""
    try:
        # Parse format: datetime_today_morning_1 or datetime_tomorrow_evening_2
        parts = datetime_str.split('_')
        day_type = parts[1]  # 'today' or 'tomorrow'
        time_type = parts[2]  # 'morning' or 'evening'
        
        # Calculate date
        today = timezone.now().date()
        if day_type == 'today':
            travel_date = today
        else:  # tomorrow
            travel_date = today + timedelta(days=1)
        
        # Set time
        departure_time = '10:00:00' if time_type == 'morning' else '21:00:00'
        
        logger.info(f"Date: {travel_date}, Time: {departure_time}")
        
        route = Route.objects.get(id=state['route_id'])
        
        # Send service class buttons
        send_service_class_buttons(phone_number, route)
        
        # Update state with date and time
        new_state = state.copy()
        new_state['travel_date'] = travel_date.isoformat()
        new_state['departure_time'] = departure_time
        update_conversation_state(phone_number, 'SELECT_CLASS', new_state)
        
    except Exception as e:
        logger.error(f"Error in datetime selection: {str(e)}", exc_info=True)
        send_text_message(phone_number, "An error occurred. Please type 'menu' to start again.")


def handle_class_selection_and_book(phone_number, customer, class_str, state):
    """
    Handle service class selection and PREPARE BOOKING with 1 seat
    Shows confirmation buttons instead of text YES/NO
    """
    try:
        # Extract class and route ID (format: economy_1, regular_2, vip_3)
        parts = class_str.split('_')
        class_type = parts[0].upper()
        
        logger.info(f"Class selected: {class_type}")
        logger.info(f"Current state: {state}")
        
        # Verify we have required state
        if 'route_id' not in state or 'travel_date' not in state or 'departure_time' not in state:
            logger.error("Missing required state data")
            send_text_message(phone_number, "❌ Session expired. Please type 'menu' to start again.")
            return
        
        route = Route.objects.get(id=state['route_id'])
        travel_date = datetime.fromisoformat(state['travel_date']).date()
        
        # Get or create trip
        trip, created = Trip.objects.get_or_create(
            route=route,
            departure_date=travel_date,
            departure_time=state['departure_time'],
            defaults={
                'bus_number': f'BUS-{route.origin[:3].upper()}-001',
                'driver_name': 'Driver',
                'status': 'SCHEDULED'
            }
        )
        
        if created:
            logger.info(f"Created new trip: {trip.id}")
        else:
            logger.info(f"Using existing trip: {trip.id}")
        
        # Get available seats and auto-assign 1 seat
        available = trip.get_available_seats()
        
        if len(available) < 1:
            send_text_message(phone_number, "❌ Sorry, no seats available for this trip. Please choose another date/time.")
            return
        
        # Auto-assign the first available seat
        selected_seat = available[0]
        num_seats = 1
        
        # Calculate price
        price = route.get_price(class_type)
        total_amount = price * num_seats
        
        logger.info(f"Auto-assigned seat: {selected_seat}, Total: {total_amount}")
        
        # Prepare booking details for confirmation
        booking_details = {
            'route_name': f"{route.origin} → {route.destination}",
            'travel_date': travel_date.strftime('%B %d, %Y'),
            'travel_time': '10:00 AM' if state['departure_time'] == '10:00:00' else '9:00 PM',
            'service_class': class_type,
            'seat_number': selected_seat,
            'total_amount': total_amount
        }
        
        # Send confirmation with buttons
        send_booking_confirmation_buttons(phone_number, booking_details)
        
        # Update state with booking details
        new_state = state.copy()
        new_state['service_class'] = class_type
        new_state['trip_id'] = trip.id
        new_state['num_seats'] = num_seats
        new_state['selected_seats'] = [selected_seat]  # List format
        new_state['total_amount'] = float(total_amount)
        update_conversation_state(phone_number, 'CONFIRM_BOOKING', new_state)
        
        logger.info(f"✅ Booking ready for confirmation with button UI")
        
    except Route.DoesNotExist:
        logger.error(f"Route not found: {state.get('route_id')}")
        send_text_message(phone_number, "❌ Route not found. Please type 'menu' to start again.")
    except Exception as e:
        logger.error(f"Error in class selection: {str(e)}", exc_info=True)
        send_text_message(phone_number, "An error occurred. Please type 'menu' to start again.")


# def handle_booking_confirmation(phone_number, customer, message, state):
#     """Handle booking confirmation (YES/NO)"""
#     if message.upper() in ['YES', 'Y', 'CONFIRM']:
#         try:
#             trip = Trip.objects.get(id=state['trip_id'])
            
#             # Create booking
#             booking = Booking.objects.create(
#                 customer=customer,
#                 trip=trip,
#                 passenger_name=customer.full_name,
#                 passenger_phone=phone_number,
#                 passenger_id_number='',
#                 seat_numbers=state['selected_seats'],
#                 service_class=state['service_class'],
#                 number_of_seats=state['num_seats'],
#                 total_amount=state['total_amount'],
#                 payment_method='MTN_MOMO',
#                 payment_status='PENDING',
#                 booking_channel='WHATSAPP'
#             )
            
#             logger.info(f"Booking created: {booking.booking_reference}")
            
#             # Reserve seats
#             for seat_num in state['selected_seats']:
#                 seat, created = Seat.objects.get_or_create(
#                     trip=trip,
#                     seat_number=seat_num,
#                     defaults={'status': 'AVAILABLE'}
#                 )
#                 seat.reserve_seat(booking, state['service_class'])
            
#             # Update available seats
#             trip.available_seats -= state['num_seats']
#             trip.save()
            
#             # Send confirmation
#             send_booking_confirmation(phone_number, booking)
            
#             # Reset state
#             conversation_state.pop(phone_number, None)
            
#         except Exception as e:
#             logger.error(f"Error creating booking: {str(e)}", exc_info=True)
#             send_text_message(phone_number, "❌ Sorry, booking failed. Please try again or contact support.")
    
#     elif message.upper() in ['NO', 'N', 'CANCEL']:
#         send_text_message(phone_number, "Booking cancelled. Type 'menu' to start again.")
#         conversation_state.pop(phone_number, None)
    
#     else:
#         send_text_message(phone_number, "Please reply *YES* to confirm or *NO* to cancel.")


# Add these functions to your whatsapp_integration/conversation_handler.py

def handle_booking_confirmation(phone_number, customer, message, state):
    """Handle booking confirmation and initiate payment"""
    if message.upper() in ['YES', 'Y', 'CONFIRM']:
        try:
            trip = Trip.objects.get(id=state['trip_id'])
            
            # Create booking
            booking = Booking.objects.create(
                customer=customer,
                trip=trip,
                passenger_name=customer.full_name,
                passenger_phone=phone_number,
                passenger_id_number='',
                seat_numbers=state['selected_seats'],
                service_class=state['service_class'],
                number_of_seats=state['num_seats'],
                total_amount=state['total_amount'],
                payment_method='MTN_MOMO',  # Default, will be set during payment
                payment_status='PENDING',
                booking_channel='WHATSAPP'
            )
            
            logger.info(f"Booking created: {booking.booking_reference}")
            
            # Reserve seats
            from bookings.models import Seat
            for seat_num in state['selected_seats']:
                seat, created = Seat.objects.get_or_create(
                    trip=trip,
                    seat_number=seat_num,
                    defaults={'status': 'AVAILABLE'}
                )
                seat.reserve_seat(booking, state['service_class'])
            
            # Update available seats
            trip.available_seats -= state['num_seats']
            trip.save()
            
            # Send booking confirmation with payment options
            send_payment_options(phone_number, booking)
            
            # Update state to wait for payment method selection
            state['booking_id'] = booking.id
            update_conversation_state(phone_number, 'SELECT_PAYMENT_METHOD', state)
            
        except Exception as e:
            logger.error(f"Error creating booking: {str(e)}")
            send_text_message(phone_number, "❌ Sorry, booking failed. Please try again or contact support.")
    
    elif message.upper() in ['NO', 'N', 'CANCEL']:
        send_text_message(phone_number, "Booking cancelled. Type 'menu' to start again.")
        conversation_state.pop(phone_number, None)
    
    else:
        send_text_message(phone_number, "Please reply *YES* to confirm or *NO* to cancel.")


def send_payment_options(phone_number, booking):
    """Send payment method selection after booking is created"""
    msg = f"""✅ *BOOKING CREATED!*

Reference: {booking.booking_reference}
Route: {booking.trip.route.origin} → {booking.trip.route.destination}
Date: {booking.trip.departure_date}
Seats: {', '.join(map(str, booking.seat_numbers))}
Total: {booking.total_amount:,.0f} XAF

━━━━━━━━━━━━━━━━━━━━━

💳 *PAYMENT OPTIONS*

Reply with:
1️⃣ MTN Mobile Money
2️⃣ Orange Money

_Payment is required to confirm your booking_"""
    
    send_text_message(phone_number, msg)


def handle_payment_method_selection(phone_number, customer, message, state):
    """Handle payment method selection and initiate payment"""
    payment_methods = {
        '1': 'MTN_MOMO',
        '2': 'ORANGE_MONEY',
        'mtn': 'MTN_MOMO',
        'orange': 'ORANGE_MONEY'
    }
    
    payment_method = payment_methods.get(message.lower())
    
    if payment_method:
        try:
            from payments.models import Payment
            from payments.flutterwave_integration import initiate_mobile_money_payment, mock_initiate_payment
            from django.conf import settings
            
            booking = Booking.objects.get(id=state['booking_id'])
            
            # Create payment record
            payment, created = Payment.objects.get_or_create(
                booking=booking,
                defaults={
                    'customer': customer,
                    'amount': booking.total_amount,
                    'payment_method': payment_method,
                    'phone_number': phone_number,
                    'status': 'PENDING'
                }
            )
            
            if not created:
                payment.payment_method = payment_method
                payment.phone_number = phone_number
                payment.status = 'PENDING'
                payment.save()
            
            # Initiate payment
            send_text_message(phone_number, "⏳ Initiating payment... Please wait.")
            
            USE_MOCK = getattr(settings, 'USE_MOCK_PAYMENT', False)
            
            if USE_MOCK:
                result = mock_initiate_payment(payment)
            else:
                result = initiate_mobile_money_payment(payment)
            
            if result['success']:
                msg = f"""💰 *PAYMENT INITIATED*

Transaction ID: {result['transaction_id']}

{result['instructions']}

⏱️ You have 5 minutes to complete payment.

After payment, it will be verified automatically."""
                
                send_text_message(phone_number, msg)
                
                # Reset conversation
                conversation_state.pop(phone_number, None)
                
                # Auto-verify after 10 seconds (for testing)
                if USE_MOCK:
                    import threading
                    import time
                    def auto_verify():
                        time.sleep(10)
                        from payments.views import verify_and_notify
                        verify_and_notify(payment)
                    threading.Thread(target=auto_verify).start()
                
            else:
                msg = f"""❌ *PAYMENT FAILED*

{result.get('error', 'Unable to initiate payment')}

Please try again or contact support."""
                
                send_text_message(phone_number, msg)
                
                # Return to payment options
                send_payment_options(phone_number, booking)
                
        except Exception as e:
            logger.error(f"Payment initiation error: {str(e)}")
            send_text_message(phone_number, "❌ Payment error. Please try again or contact support.")
    
    else:
        send_text_message(phone_number, "Please reply with *1* for MTN or *2* for Orange.")


# Add to the message routing in handle_incoming_message():
# elif current_step == 'SELECT_PAYMENT_METHOD':
#     logger.info("Handling payment method selection")
#     handle_payment_method_selection(phone_number, customer, message_body, state)

def handle_parcel_tracking(phone_number, customer, tracking_number):
    """Handle parcel tracking lookup"""
    try:
        parcel = Parcel.objects.get(tracking_number=tracking_number.upper())
        
        msg = f"""📦 *Parcel Status*

Tracking: {parcel.tracking_number}
From: {parcel.origin}
To: {parcel.destination}
Status: {parcel.get_status_display()}
Recipient: {parcel.recipient_name}

Registered: {parcel.registered_at.strftime('%Y-%m-%d %H:%M')}"""
        
        if parcel.arrived_at:
            msg += f"\n✅ Arrived: {parcel.arrived_at.strftime('%Y-%m-%d %H:%M')}"
        
        send_text_message(phone_number, msg)
        
    except Parcel.DoesNotExist:
        send_text_message(phone_number, "❌ Parcel not found. Please check the tracking number and try again.")
    
    # Return to main menu
    handle_start(phone_number, customer)


def handle_view_bookings(phone_number, customer):
    """Show customer's recent bookings"""
    bookings = Booking.objects.filter(customer=customer).order_by('-created_at')[:5]
    
    if bookings:
        msg = "📋 *Your Recent Bookings*\n\n"
        for booking in bookings:
            msg += f"• {booking.booking_reference}\n"
            msg += f"  {booking.trip.route.origin} → {booking.trip.route.destination}\n"
            msg += f"  {booking.trip.departure_date} - {booking.get_payment_status_display()}\n\n"
    else:
        msg = "You have no bookings yet.\n\nType 'menu' to book your first trip!"
    
    send_text_message(phone_number, msg.strip())
    
    # Return to main menu after brief delay
    import time
    time.sleep(1)
    handle_start(phone_number, customer)


def handle_loyalty_check(phone_number, customer):
    """Check and display loyalty points"""
    msg = f"""🎁 *Your Loyalty Status*

Total Trips: {customer.total_trips}
Current Points: {customer.loyalty_points}/10

{'🎉 Congratulations! You have earned a free ticket!' if customer.loyalty_points >= 10 else f'Book {10 - customer.loyalty_points} more trips to earn a free ticket!'}"""
    
    send_text_message(phone_number, msg)
    
    # Return to main menu
    import time
    time.sleep(1)
    handle_start(phone_number, customer)


def handle_help(phone_number):
    """Show help and contact information"""
    msg = """ℹ️ *Help & Support*

📞 Call: +237 654 774 284
📧 Email: vatican@busagency.com
🕐 Office Hours: 5 AM - 10 PM

For urgent assistance, please call us directly.

Type 'menu' to return to main menu."""
    
    send_text_message(phone_number, msg)


def update_conversation_state(phone_number, step, data):
    """Update conversation state"""
    conversation_state[phone_number] = {
        'step': step,
        **data
    }
    logger.info(f"✅ Updated state for {phone_number}: step={step}")