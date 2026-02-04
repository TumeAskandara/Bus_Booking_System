from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from django.conf import settings
import os
from datetime import datetime

def create_ticket_pdf(booking):
    """
    Generate PDF ticket for a booking
    Returns: path to generated PDF file
    """
    # Create tickets directory if not exists
    tickets_dir = os.path.join(settings.MEDIA_ROOT, 'tickets')
    os.makedirs(tickets_dir, exist_ok=True)
    
    # Generate filename
    filename = f"ticket_{booking.booking_reference}.pdf"
    filepath = os.path.join(tickets_dir, filename)
    
    # Create PDF
    doc = SimpleDocTemplate(filepath, pagesize=A4)
    elements = []
    
    # Styles
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        textColor=colors.HexColor('#2c3e50'),
        spaceAfter=30,
        alignment=TA_CENTER
    )
    
    # Title
    elements.append(Paragraph("🚌 BUS TICKET", title_style))
    elements.append(Spacer(1, 0.3*inch))
    
    # Booking Information
    booking_data = [
        ['Booking Reference:', booking.booking_reference],
        ['Passenger Name:', booking.passenger_name],
        ['Phone Number:', booking.passenger_phone],
        ['ID Number:', booking.passenger_id_number],
    ]
    
    elements.append(Paragraph("<b>Passenger Information</b>", styles['Heading2']))
    booking_table = Table(booking_data, colWidths=[2.5*inch, 3.5*inch])
    booking_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#ecf0f1')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 11),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('GRID', (0, 0), (-1, -1), 1, colors.grey)
    ]))
    elements.append(booking_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Trip Information
    trip_data = [
        ['Route:', f"{booking.trip.route.origin} → {booking.trip.route.destination}"],
        ['Departure Date:', booking.trip.departure_date.strftime('%A, %B %d, %Y')],
        ['Departure Time:', booking.trip.get_departure_time_display()],
        ['Bus Number:', booking.trip.bus_number],
        ['Seat Numbers:', ', '.join(map(str, booking.seat_numbers))],
        ['Service Class:', booking.service_class],
    ]
    
    elements.append(Paragraph("<b>Trip Information</b>", styles['Heading2']))
    trip_table = Table(trip_data, colWidths=[2.5*inch, 3.5*inch])
    trip_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#ecf0f1')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 11),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('GRID', (0, 0), (-1, -1), 1, colors.grey)
    ]))
    elements.append(trip_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Payment Information
    payment_data = [
        ['Number of Seats:', str(booking.number_of_seats)],
        ['Total Amount:', f"{booking.total_amount:,.0f} XAF"],
        ['Payment Method:', booking.get_payment_method_display()],
        ['Payment Status:', booking.payment_status],
    ]
    
    elements.append(Paragraph("<b>Payment Information</b>", styles['Heading2']))
    payment_table = Table(payment_data, colWidths=[2.5*inch, 3.5*inch])
    payment_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#ecf0f1')),
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.black),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 11),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),
        ('GRID', (0, 0), (-1, -1), 1, colors.grey)
    ]))
    elements.append(payment_table)
    elements.append(Spacer(1, 0.5*inch))
    
    # Footer
    footer_style = ParagraphStyle(
        'Footer',
        parent=styles['Normal'],
        fontSize=9,
        textColor=colors.grey,
        alignment=TA_CENTER
    )
    elements.append(Paragraph("Please arrive 30 minutes before departure time.", footer_style))
    elements.append(Paragraph("Present this ticket at the boarding gate.", footer_style))
    elements.append(Spacer(1, 0.2*inch))
    elements.append(Paragraph(f"Issued: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", footer_style))
    
    # Build PDF
    doc.build(elements)
    
    # Return relative path for URL
    return os.path.join('media', 'tickets', filename)


def send_sms(phone_number, message):
    """
    Send SMS notification
    Implement with your SMS provider (Twilio, Africa's Talking, etc.)
    """
    # TODO: Implement SMS sending
    print(f"SMS to {phone_number}: {message}")
    return True

