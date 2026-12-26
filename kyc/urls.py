from django.urls import path
from django.contrib.auth.views import LogoutView
from .views import (
    KYCAddressView,
    KYCDeclarationView, 
    KYCDocumentView,
    KYCPhotoSignatureView,
    KYCPreviewView, 
    KYCProfileMeView,
)

urlpatterns = [
    path("profile/", KYCProfileMeView.as_view(), name="kyc_profile_me"),
    path("address/", KYCAddressView.as_view(), name="kyc_address_me"),
    path("media/", KYCPhotoSignatureView.as_view(), name="kyc_photo_signature"),
    path("documents/",KYCDocumentView.as_view(), name="kyc_document_list_create"),
    path("declaration/", KYCDeclarationView.as_view(), name="kyc_declaration"),
    path("preview/", KYCPreviewView.as_view(), name="kyc_profile_preview"),
]