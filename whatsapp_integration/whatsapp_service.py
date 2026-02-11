# -*- coding: utf-8 -*-
"""
WhatsApp Service using Meta Cloud API
Supports interactive buttons, lists, and rich messages
Includes payment method selection buttons
"""
import requests
from django.conf import settings
from datetime import timedelta
import logging
import json

logger = logging.getLogger(__name__)


def send_whatsapp_message(to_number, message_type='text', **kwargs):
    """
    Send message via WhatsApp Business API (Meta Cloud API)
    
    Args:
        to_number: Phone number (format: 237670123456)
        message_type: 'text', 'interactive', 'template'
        **kwargs: Additional parameters based on message type
    """
    try:
        # Format phone number (remove + and spaces)
        phone = to_number.replace('+', '').replace(' ', '').replace('whatsapp:', '')
        
        url = f"{settings.WHATSAPP_API_URL}/{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
        
        headers = {
            'Authorization': f'Bearer {settings.WHATSAPP_ACCESS_TOKEN}',
            'Content-Type': 'application/json'
        }
        
        # Build payload based on message type
        if message_type == 'text':
            payload = {
                'messaging_product': 'whatsapp',
                'to': phone,
                'type': 'text',
                'text': {'body': kwargs.get('text', '')}
            }
        elif message_type == 'interactive':
            payload = {
                'messaging_product': 'whatsapp',
                'to': phone,
                'type': 'interactive',
                'interactive': kwargs.get('interactive')
            }
        else:
            payload = {
                'messaging_product': 'whatsapp',
                'to': phone,
                'type': message_type,
                **kwargs
            }
        
        logger.info(f"Sending {message_type} to {phone}")
        
        response = requests.post(url, headers=headers, json=payload, timeout=10)
        
        if response.status_code == 200:
            logger.info(f"Message sent successfully to {phone}")
            return {'success': True, 'response': response.json()}
        else:
            logger.error(f"Failed to send message: {response.text}")
            return {'success': False, 'error': response.text}
            
    except Exception as e:
        logger.error(f"Error sending WhatsApp message: {str(e)}")
        return {'success': False, 'error': str(e)}


def send_text_message(to_number, text):
    """Send simple text message"""
    return send_whatsapp_message(to_number, 'text', text=text)


def send_welcome_menu(to_number):
    """Send main menu with clickable buttons (list format)"""
    interactive = {
        'type': 'list',
        'header': {
            'type': 'text',
            'text': '🚌 Vatican Agency'
        },
        'body': {
            'text': 'Welcome! 👋 to Vatican, Choose a service from the menu below to get started.'
        },
        'footer': {
            'text': 'Fast & Reliable Service'
        },
        'action': {
            'button': 'Main Menu 📋',
            'sections': [
                {
                    'title': 'Our Services',
                    'rows': [
                        {
                            'id': 'book_ticket',
                            'title': '🎫 Book Bus Ticket',
                            'description': 'Reserve your seat now'
                        },
                        {
                            'id': 'track_parcel',
                            'title': '📦 Track Parcel',
                            'description': 'Check delivery status'
                        },
                        {
                            'id': 'my_bookings',
                            'title': '📋 My Bookings',
                            'description': 'View your trips'
                        },
                        {
                            'id': 'loyalty_points',
                            'title': '🎁 Loyalty Points',
                            'description': 'Check your rewards'
                        },
                        {
                            'id': 'help',
                            'title': '❓ Help & Support',
                            'description': 'Get assistance'
                        }
                    ]
                }
            ]
        }
    }
    
    return send_whatsapp_message(to_number, 'interactive', interactive=interactive)


def send_route_menu(to_number):
    """Send available routes as an interactive list"""
    from bookings.models import Route
    
    routes = Route.objects.filter(is_active=True).order_by('origin', 'destination')[:10]
    
    if not routes.exists():
        logger.warning("No active routes to display")
        return send_text_message(to_number, "❌ No routes are currently available. Please contact support.")
    
    rows = []
    for route in routes:
        title = f'{route.origin} → {route.destination}'
        description = f"From {route.economy_price:,.0f} XAF | {route.distance_km}km"
        
        rows.append({
            'id': f'route_{route.id}',
            'title': title[:24],  # WhatsApp limit: 24 chars
            'description': description[:72]  # WhatsApp limit: 72 chars
        })
    
    interactive = {
        'type': 'list',
        'header': {
            'type': 'text',
            'text': '🗺️ Select Your Route'
        },
        'body': {
            'text': f'We have {routes.count()} routes available. Select your destination to continue booking.'
        },
        'footer': {
            'text': 'Tap to view all routes'
        },
        'action': {
            'button': 'View Routes 🚌',
            'sections': [
                {
                    'title': 'Available Routes',
                    'rows': rows
                }
            ]
        }
    }
    
    return send_whatsapp_message(to_number, 'interactive', interactive=interactive)


def send_date_time_selection_buttons(to_number, route):
    """Send date and time selection as interactive list"""
    from django.utils import timezone
    
    today = timezone.now().date()
    tomorrow = today + timedelta(days=1)
    
    interactive = {
        'type': 'list',
        'header': {
            'type': 'text',
            'text': f'🗺️ {route.origin} → {route.destination}'
        },
        'body': {
            'text': f'Route selected! Distance: {route.distance_km}km\n\n📅 *Choose your travel date and time:*'
        },
        'footer': {
            'text': 'Select date & time'
        },
        'action': {
            'button': 'View Schedule 📅',
            'sections': [
                {
                    'title': 'Departure Schedule',
                    'rows': [
                        {
                            'id': f'datetime_today_morning_{route.id}',
                            'title': '✅ Today Morning',
                            'description': f'{today.strftime("%b %d")} at 10:00 AM'
                        },
                        {
                            'id': f'datetime_today_evening_{route.id}',
                            'title': '✅ Today Evening',
                            'description': f'{today.strftime("%b %d")} at 9:00 PM'
                        },
                        {
                            'id': f'datetime_tomorrow_morning_{route.id}',
                            'title': '✅ Tomorrow Morning',
                            'description': f'{tomorrow.strftime("%b %d")} at 10:00 AM'
                        },
                        {
                            'id': f'datetime_tomorrow_evening_{route.id}',
                            'title': '✅ Tomorrow Evening',
                            'description': f'{tomorrow.strftime("%b %d")} at 9:00 PM'
                        }
                    ]
                }
            ]
        }
    }
    
    return send_whatsapp_message(to_number, 'interactive', interactive=interactive)


def send_service_class_buttons(to_number, route):
    """Send service class selection with reply buttons"""
    interactive = {
        'type': 'button',
        'body': {
            'text': f'*Route Selected*\n{route.origin} → {route.destination}\n\n💰 *Choose Your Service Class:*\n\n(1 seat will be automatically reserved)'
        },
        'action': {
            'buttons': [
                {
                    'type': 'reply',
                    'reply': {
                        'id': f'economy_{route.id}',
                        'title': f'💺 {route.economy_price:,.0f} XAF'
                    }
                },
                {
                    'type': 'reply',
                    'reply': {
                        'id': f'regular_{route.id}',
                        'title': f'⭐ {route.regular_price:,.0f} XAF'
                    }
                },
                {
                    'type': 'reply',
                    'reply': {
                        'id': f'vip_{route.id}',
                        'title': f'💎 {route.vip_price:,.0f} XAF'
                    }
                }
            ]
        },
        'footer': {
            'text': 'Economy | Regular | VIP'
        }
    }
    
    return send_whatsapp_message(to_number, 'interactive', interactive=interactive)


def send_booking_confirmation_buttons(to_number, booking_details):
    """Send booking confirmation with Confirm/Cancel buttons"""
    route_name = booking_details['route_name']
    travel_date = booking_details['travel_date']
    travel_time = booking_details['travel_time']
    service_class = booking_details['service_class']
    seat_number = booking_details['seat_number']
    total_amount = booking_details['total_amount']
    
    interactive = {
        'type': 'button',
        'body': {
            'text': f"""✅ *Confirm Your Booking*

🗺️ Route: {route_name}
📅 Date: {travel_date}
🕐 Time: {travel_time}
💺 Class: {service_class}
🪑 Seat: {seat_number}
💰 Total: {total_amount:,.0f} XAF

Please confirm your booking:"""
        },
        'action': {
            'buttons': [
                {
                    'type': 'reply',
                    'reply': {
                        'id': 'confirm_booking',
                        'title': '✅ Confirm'
                    }
                },
                {
                    'type': 'reply',
                    'reply': {
                        'id': 'cancel_booking',
                        'title': '❌ Cancel'
                    }
                }
            ]
        },
        'footer': {
            'text': 'Review your booking details'
        }
    }
    
    return send_whatsapp_message(to_number, 'interactive', interactive=interactive)


def send_payment_method_buttons(to_number, booking):
    """Send payment method selection with MTN and Orange buttons"""
    seats_str = ', '.join(map(str, booking.seat_numbers))
    
    interactive = {
        'type': 'button',
        'body': {
            'text': f"""✅ *BOOKING CREATED!*

🎫 Reference: {booking.booking_reference}
🗺️ Route: {booking.trip.route.origin} → {booking.trip.route.destination}
📅 Date: {booking.trip.departure_date.strftime('%b %d, %Y')}
💺 Seat: {seats_str}
💰 Total: {booking.total_amount:,.0f} XAF

━━━━━━━━━━━━━━━━━━━━━

💳 *SELECT PAYMENT METHOD*

Choose how you want to pay:"""
        },
        'action': {
            'buttons': [
                {
                    'type': 'reply',
                    'reply': {
                        'id': 'pay_mtn',
                        'title': '📱 MTN MoMo'
                    }
                },
                {
                    'type': 'reply',
                    'reply': {
                        'id': 'pay_orange',
                        'title': '🍊 Orange Money'
                    }
                }
            ]
        },
        'footer': {
            'text': 'Payment required to confirm'
        }
    }
    
    return send_whatsapp_message(to_number, 'interactive', interactive=interactive)


def send_booking_confirmation(to_number, booking):
    """Send booking confirmation with all details (legacy/fallback)"""
    seats_str = ', '.join(map(str, booking.seat_numbers))
    
    text = f"""
✅ *BOOKING CONFIRMED!*

━━━━━━━━━━━━━━━━━━━━━
📋 *Booking Details*
━━━━━━━━━━━━━━━━━━━━━

🎫 Reference: *{booking.booking_reference}*

👤 Passenger: {booking.passenger_name}

🗺️ Route: {booking.trip.route.origin} → {booking.trip.route.destination}

📅 Date: {booking.trip.departure_date.strftime('%B %d, %Y')}

🕐 Time: {booking.trip.get_departure_time_display()}

💺 Seat: {seats_str}

🎫 Class: {booking.get_service_class_display()}

💰 Total: *{booking.total_amount:,.0f} XAF*

━━━━━━━━━━━━━━━━━━━━━
⚠️ *Important*
━━━━━━━━━━━━━━━━━━━━━

• Arrive *30 minutes* before departure
• Bring a valid ID card
• Show this message at check-in

💳 *Payment*
Please pay via MTN or Orange Mobile Money

━━━━━━━━━━━━━━━━━━━━━

Safe travels! 🚌

_Type 'menu' to return to main menu_
    """
    
    return send_text_message(to_number, text.strip())


def send_parcel_arrival_notification(parcel):
    """Send parcel arrival notification"""
    text = f"""
📦 *PARCEL ARRIVED!*

━━━━━━━━━━━━━━━━━━━━━

Your package is ready for collection!

🔢 Tracking: *{parcel.tracking_number}*

👤 Recipient: {parcel.recipient_name}

📍 From: {parcel.origin}
📍 To: {parcel.destination}

━━━━━━━━━━━━━━━━━━━━━
⏰ *Collection Details*
━━━━━━━━━━━━━━━━━━━━━

🏢 Office Hours: 8:00 AM - 6:00 PM

⚠️ Requirements:
• Valid ID card
• This tracking number

━━━━━━━━━━━━━━━━━━━━━

Please collect as soon as possible.

_Type 'menu' for main menu_
    """
    
    return send_text_message(parcel.recipient_phone, text.strip())