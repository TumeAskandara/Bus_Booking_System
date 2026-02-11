# -*- coding: utf-8 -*-
"""
Flutterwave Payment Integration
Supports: MTN Mobile Money, Orange Money with USSD Push
Documentation: https://developer.flutterwave.com/docs
"""
from rave_python import Rave, RaveExceptions  # Misc removed - not needed
from django.conf import settings
import uuid
import logging

logger = logging.getLogger(__name__)


def get_rave_client():
    """Initialize Flutterwave Rave client"""
    return Rave(
        settings.FLUTTERWAVE_PUBLIC_KEY,
        settings.FLUTTERWAVE_SECRET_KEY,
        usingEnv=False  
    )


def initiate_mobile_money_payment(payment):
    """
    Initiate Mobile Money payment via Flutterwave
    Supports both MTN and Orange Money with USSD push
    
    Args:
        payment: Payment object
    
    Returns:
        dict: Result with success status and instructions
    """
    try:
        rave = get_rave_client()
        
        # Generate unique transaction reference
        tx_ref = f"BKG-{payment.booking.id}-{uuid.uuid4().hex[:8].upper()}"
        
        # Format phone number for Cameroon
        phone = format_cameroon_phone(payment.phone_number)
        
        # Determine network (voucher code) based on phone prefix
        network = get_network_from_phone(phone)
        
        # Prepare payment payload
        payload = {
            "tx_ref": tx_ref,
            "amount": str(int(payment.amount)),
            "currency": "XAF",
            "email": payment.customer.email or f"{payment.customer.phone_number}@busagency.cm",
            "phone_number": phone,
            "fullname": payment.customer.full_name,
            "redirect_url": f"{settings.FRONTEND_URL}/payment/callback",
            "meta": {
                "booking_reference": payment.booking.booking_reference,
                "booking_id": payment.booking.id,
                "customer_id": payment.customer.id,
            }
        }
        
        # Add network-specific fields
        if payment.payment_method == 'MTN_MOMO':
            payload['voucher'] = network  # 'MTN' for MTN Cameroon
        elif payment.payment_method == 'ORANGE_MONEY':
            payload['voucher'] = network  # 'Orange' for Orange Cameroon
        
        logger.info(f"Initiating Flutterwave mobile money payment: {tx_ref}")
        logger.info(f"Network: {network}, Phone: {phone}, Amount: {payment.amount} XAF")
        
        # Initiate mobile money charge
        response = rave.MobileMoney.charge(payload)
        
        logger.info(f"Flutterwave response: {response}")
        
        if response.get("error"):
            error_msg = response.get("validationError") or response.get("error")
            logger.error(f"Flutterwave error: {error_msg}")
            return {
                'success': False,
                'error': f'Payment initiation failed: {error_msg}'
            }
        
        # Check response status
        status = response.get("status")
        
        if status == "success":
            # Payment initiated successfully
            flw_ref = response.get("flwRef") or response.get("txRef")
            
            # Update payment record
            payment.flutterwave_tx_ref = tx_ref
            payment.flutterwave_transaction_id = flw_ref
            payment.save()
            
            return {
                'success': True,
                'transaction_id': tx_ref,
                'flw_ref': flw_ref,
                'instructions': f'🔔 Please check your phone for {payment.get_payment_method_display()} payment prompt and enter your PIN to complete payment.'
            }
        else:
            error_msg = response.get("message", "Payment initiation failed")
            logger.error(f"Flutterwave payment failed: {error_msg}")
            return {
                'success': False,
                'error': error_msg
            }
            
    except RaveExceptions.IncompletePaymentDetailsError as e:
        logger.error(f"Incomplete payment details: {str(e)}")
        return {
            'success': False,
            'error': 'Incomplete payment details. Please check phone number and try again.'
        }
    except Exception as e:
        logger.error(f"Flutterwave payment error: {str(e)}", exc_info=True)
        return {
            'success': False,
            'error': f'Payment error: {str(e)}'
        }


def verify_payment_status(payment):
    """
    Verify payment status with Flutterwave.
    Uses rave.MobileMoney.verify() — no Misc class needed.

    Args:
        payment: Payment object

    Returns:
        dict: Status result
    """
    try:
        rave = get_rave_client()

        tx_ref = payment.flutterwave_tx_ref or payment.transaction_id

        if not tx_ref:
            return {
                'status': 'ERROR',
                'message': 'No transaction reference found'
            }

        logger.info(f"Verifying payment: {tx_ref}")

        # Verify using MobileMoney — works for both MTN and Orange
        response = rave.MobileMoney.verify(tx_ref)

        logger.info(f"Verification response: {response}")

        if response.get("error"):
            return {
                'status': 'ERROR',
                'message': response.get("error", "Verification failed")
            }

        # rave_python wraps the result in "transactionComplete"
        data = response.get("transactionComplete", response)
        status = str(data.get("status", "")).lower()
        charged_amount = float(data.get("amount", 0))
        currency = data.get("currency", "")

        # Update Flutterwave transaction ID if missing
        flw_ref = data.get("flwRef") or data.get("txRef")
        if not payment.flutterwave_transaction_id and flw_ref:
            payment.flutterwave_transaction_id = flw_ref
            payment.save()

        if status == "successful" and currency == "XAF" and charged_amount >= float(payment.amount):
            return {
                'status': 'SUCCESS',
                'message': 'Payment verified successfully',
                'amount': charged_amount,
                'currency': currency
            }
        elif status in ["pending", "pending_validation"]:
            return {
                'status': 'PENDING',
                'message': 'Payment is being processed. Please wait a moment and try again.'
            }
        elif status == "failed":
            return {
                'status': 'FAILED',
                'message': data.get("payment_error_message", "Payment failed")
            }
        else:
            return {
                'status': 'UNKNOWN',
                'message': f'Unknown payment status: {status}'
            }

    except RaveExceptions.TransactionVerificationError as e:
        logger.error(f"Transaction verification error: {e.err}", exc_info=True)
        return {
            'status': 'ERROR',
            'message': f'Verification error: {e.err}'
        }
    except Exception as e:
        logger.error(f"Payment verification error: {str(e)}", exc_info=True)
        return {
            'status': 'ERROR',
            'message': f'Verification error: {str(e)}'
        }


def format_cameroon_phone(phone):
    """
    Format phone number for Cameroon
    Input: 237670123456, +237670123456, 670123456, 670 123 456
    Output: 237670123456
    """
    phone = ''.join(filter(str.isdigit, phone))
    phone = phone.lstrip('0')
    if not phone.startswith('237'):
        phone = '237' + phone
    return phone


def get_network_from_phone(phone):
    """
    Determine mobile network from phone number

    Cameroon Mobile Prefixes:
    - MTN: 650-654, 670-683
    - Orange: 655-659, 690-699
    """
    if phone.startswith('237') and len(phone) >= 6:
        prefix = phone[3:6]
    else:
        prefix = phone[:3]

    mtn_prefixes = ['650', '651', '652', '653', '654', '670', '671', '672', '673', '674',
                    '675', '676', '677', '678', '679', '680', '681', '682', '683']

    orange_prefixes = ['655', '656', '657', '658', '659', '690', '691', '692', '693',
                       '694', '695', '696', '697', '698', '699']

    if prefix in mtn_prefixes:
        return 'MTN'
    elif prefix in orange_prefixes:
        return 'Orange'
    else:
        logger.warning(f"Unknown prefix {prefix}, defaulting to MTN")
        return 'MTN'


def get_transaction_fee(amount):
    """
    Calculate Flutterwave transaction fee
    Fee: 1.4% + 100 XAF processing fee
    """
    percentage_fee = amount * 0.014
    processing_fee = 100
    return round(percentage_fee + processing_fee, 2)


# Testing/Mock functions
def mock_initiate_payment(payment):
    """Mock payment for testing without actual API calls"""
    tx_ref = f"MOCK-{uuid.uuid4().hex[:12].upper()}"

    payment.flutterwave_tx_ref = tx_ref
    payment.transaction_id = tx_ref
    payment.save()

    logger.info(f"🧪 MOCK payment initiated: {tx_ref}")

    return {
        'success': True,
        'transaction_id': tx_ref,
        'flw_ref': f'FLW-MOCK-{uuid.uuid4().hex[:8]}',
        'instructions': '🧪 MOCK: Payment will auto-complete in 10 seconds for testing'
    }


def mock_verify_payment(payment):
    """Mock payment verification for testing"""
    logger.info(f"🧪 MOCK payment verification: {payment.flutterwave_tx_ref}")

    return {
        'status': 'SUCCESS',
        'message': 'Mock payment successful',
        'amount': float(payment.amount),
        'currency': 'XAF'
    }