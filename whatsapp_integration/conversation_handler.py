# -*- coding: utf-8 -*-
"""
WhatsApp Conversation Handler for Meta Cloud API
Handles all incoming messages including interactive button/list responses
"""
from bookings.models import Customer, Route, Trip, Booking, Parcel, Seat
from .whatsapp_service import (
    send_welcome_menu, 
    send_route_menu,
    send_service_class_buttons,
    send_time_selection_buttons,
    send_text_message,
    send_booking_confirmation,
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
        
        # Handle based on message content or current step
        # Start/Menu commands
        if message_body.lower() in ['hi', 'hello', 'menu', 'start']:
            handle_start(from_number, customer)
        
        # Main menu selections (from list)
        elif message_body == 'book_ticket':
            logger.info("User selected: Book Ticket")
            handle_book_ticket(from_number, customer)
        
        elif message_body == 'track_parcel':
            logger.info("User selected: Track Parcel")
            send_text_message(from_number, "📦 Please enter your parcel tracking number:")
            update_conversation_state(from_number, 'TRACK_PARCEL', {})
        
        elif message_body == 'my_bookings':
            logger.info("User selected: My Bookings")
            handle_view_bookings(from_number, customer)
        
        elif message_body == 'loyalty_points':
            logger.info("User selected: Loyalty Points")
            handle_loyalty_check(from_number, customer)
        
        elif message_body == 'help':
            logger.info("User selected: Help")
            handle_help(from_number)
        
        # Route selection (from list - format: route_1, route_2, etc.)
        elif message_body.startswith('route_'):
            logger.info(f"User selected route: {message_body}")
            handle_route_selection(from_number, customer, message_body, state)
        
        # Service class selection (from buttons - format: economy_1, regular_1, vip_1)
        elif message_body.startswith(('economy_', 'regular_', 'vip_')):
            logger.info(f"User selected class: {message_body}")
            handle_class_selection(from_number, customer, message_body, state)
        
        # Time selection (from buttons - format: time_morning, time_evening)
        elif message_body.startswith('time_'):
            logger.info(f"User selected time: {message_body}")
            handle_time_selection(from_number, customer, message_body, state)
        
        # Date selection (text input in format YYYY-MM-DD)
        elif current_step == 'SELECT_DATE':
            logger.info("Handling date selection")
            handle_date_input(from_number, customer, message_body, state)
        
        # Seat quantity selection (text input: 1-5)
        elif current_step == 'SELECT_SEATS':
            logger.info("Handling seat selection")
            handle_seat_input(from_number, customer, message_body, state)
        
        # Booking confirmation (YES/NO)
        elif current_step == 'CONFIRM_BOOKING':
            logger.info("Handling booking confirmation")
            handle_booking_confirmation(from_number, customer, message_body, state)
        
        # Parcel tracking (tracking number input)
        elif current_step == 'TRACK_PARCEL':
            logger.info("Handling parcel tracking")
            handle_parcel_tracking(from_number, customer, message_body)
        
        else:
            logger.warning(f"Unhandled state or message: step={current_step}, message={message_body}")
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
        
        # Ask for date
        tomorrow = (timezone.now() + timedelta(days=1)).strftime('%Y-%m-%d')
        msg = f"""📅 *Select Travel Date*

Route: {route.origin} → {route.destination}

Please enter date in format: YYYY-MM-DD
Example: {tomorrow}

Earliest booking: Tomorrow"""
        
        send_text_message(phone_number, msg)
        
        state['route_id'] = route.id
        update_conversation_state(phone_number, 'SELECT_DATE', state)
        
    except Route.DoesNotExist:
        logger.error(f"Route not found: {route_id_str}")
        send_text_message(phone_number, "Sorry, that route is not available. Please try again.")
    except Exception as e:
        logger.error(f"Error in route selection: {str(e)}")
        send_text_message(phone_number, "An error occurred. Please type 'menu' to start again.")


def handle_date_input(phone_number, customer, date_str, state):
    """Handle date input from user"""
    try:
        travel_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        
        if travel_date < timezone.now().date():
            send_text_message(phone_number, "❌ Cannot book for past dates. Please enter a future date.")
            return
        
        logger.info(f"Valid date selected: {travel_date}")
        
        # Send time selection buttons
        send_time_selection_buttons(phone_number)
        
        state['travel_date'] = travel_date.isoformat()
        update_conversation_state(phone_number, 'SELECT_TIME', state)
        
    except ValueError:
        send_text_message(phone_number, "❌ Invalid date format. Please use YYYY-MM-DD (e.g., 2026-02-05)")


def handle_time_selection(phone_number, customer, time_str, state):
    """Handle time selection from buttons"""
    try:
        # Extract time (format: time_morning or time_evening)
        time_map = {
            'time_morning': '10:00:00',
            'time_evening': '21:00:00'
        }
        
        departure_time = time_map.get(time_str)
        if not departure_time:
            logger.error(f"Invalid time selection: {time_str}")
            return
        
        logger.info(f"Time selected: {departure_time}")
        
        route = Route.objects.get(id=state['route_id'])
        
        # Send service class buttons
        send_service_class_buttons(phone_number, route)
        
        state['departure_time'] = departure_time
        update_conversation_state(phone_number, 'SELECT_CLASS', state)
        
    except Exception as e:
        logger.error(f"Error in time selection: {str(e)}")


def handle_class_selection(phone_number, customer, class_str, state):
    """Handle service class selection from buttons"""
    try:
        # Extract class and route ID (format: economy_1, regular_2, vip_3)
        parts = class_str.split('_')
        class_type = parts[0].upper()
        
        logger.info(f"Class selected: {class_type}")
        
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
        
        # Show available seats
        available = trip.get_available_seats()
        
        msg = f"""💺 *Select Number of Seats*

Available seats: {len(available)}
Sample seats: {', '.join(map(str, available[:20]))}{'...' if len(available) > 20 else ''}

*How many seats do you need?*
Enter a number from 1 to 5"""
        
        send_text_message(phone_number, msg)
        
        state['service_class'] = class_type
        state['trip_id'] = trip.id
        update_conversation_state(phone_number, 'SELECT_SEATS', state)
        
    except Exception as e:
        logger.error(f"Error in class selection: {str(e)}")


def handle_seat_input(phone_number, customer, num_str, state):
    """Handle seat quantity input"""
    try:
        num_seats = int(num_str)
        
        if not (1 <= num_seats <= 5):
            send_text_message(phone_number, "❌ Please enter a number between 1 and 5.")
            return
        
        trip = Trip.objects.get(id=state['trip_id'])
        available = trip.get_available_seats()
        
        if num_seats > len(available):
            send_text_message(phone_number, f"❌ Only {len(available)} seats available. Please enter a smaller number.")
            return
        
        # Auto-assign seats
        selected_seats = available[:num_seats]
        route = Route.objects.get(id=state['route_id'])
        price = route.get_price(state['service_class'])
        total_amount = price * num_seats
        
        logger.info(f"Seats selected: {selected_seats}, Total: {total_amount}")
        
        # Send confirmation
        msg = f"""✅ *Confirm Your Booking*

Route: {route.origin} → {route.destination}
Date: {state['travel_date']}
Time: {'10:00 AM' if state['departure_time'] == '10:00:00' else '9:00 PM'}
Class: {state['service_class']}
Seats: {', '.join(map(str, selected_seats))}
Total: {total_amount:,.0f} XAF

Reply *YES* to confirm or *NO* to cancel."""
        
        send_text_message(phone_number, msg)
        
        state['num_seats'] = num_seats
        state['selected_seats'] = selected_seats
        state['total_amount'] = float(total_amount)
        update_conversation_state(phone_number, 'CONFIRM_BOOKING', state)
        
    except ValueError:
        send_text_message(phone_number, "❌ Please enter a valid number (1-5).")
    except Exception as e:
        logger.error(f"Error in seat selection: {str(e)}")


def handle_booking_confirmation(phone_number, customer, message, state):
    """Handle booking confirmation (YES/NO)"""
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
                payment_method='MTN_MOMO',
                payment_status='PENDING',
                booking_channel='WHATSAPP'
            )
            
            logger.info(f"Booking created: {booking.booking_reference}")
            
            # Reserve seats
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
            
            # Send confirmation
            send_booking_confirmation(phone_number, booking)
            
            # Reset state
            conversation_state.pop(phone_number, None)
            
        except Exception as e:
            logger.error(f"Error creating booking: {str(e)}")
            send_text_message(phone_number, "❌ Sorry, booking failed. Please try again or contact support.")
    
    elif message.upper() in ['NO', 'N', 'CANCEL']:
        send_text_message(phone_number, "Booking cancelled. Type 'menu' to start again.")
        conversation_state.pop(phone_number, None)
    
    else:
        send_text_message(phone_number, "Please reply *YES* to confirm or *NO* to cancel.")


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

📞 Call: +237 XXX XXX XXX
📧 Email: support@busagency.com
🕐 Office Hours: 8 AM - 6 PM

For urgent assistance, please call us directly.

Type 'menu' to return to main menu."""
    
    send_text_message(phone_number, msg)


def update_conversation_state(phone_number, step, data):
    """Update conversation state"""
    conversation_state[phone_number] = {
        'step': step,
        **data
    }
    logger.info(f"Updated state for {phone_number}: step={step}")
