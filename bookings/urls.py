from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    CustomerViewSet,
    RouteViewSet,
    TripViewSet,
    BookingViewSet,
    ParcelViewSet,
    FreeTicketViewSet
)

router = DefaultRouter()
router.register(r'customers', CustomerViewSet, basename='customer')
router.register(r'routes', RouteViewSet, basename='route')
router.register(r'trips', TripViewSet, basename='trip')
router.register(r'', BookingViewSet, basename='booking')  # Main bookings endpoint
router.register(r'parcels', ParcelViewSet, basename='parcel')
router.register(r'free-tickets', FreeTicketViewSet, basename='free-ticket')

urlpatterns = [
    path('', include(router.urls)),
]