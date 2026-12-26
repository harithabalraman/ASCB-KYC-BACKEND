from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from .models import KYCAddress, KYCDeclaration, KYCDocument, KYCPhotoSignature, KYCProfile

from .serializers import (
    KYCAddressSerializer, 
    KYCDeclarationSerializer, 
    KYCDocumentSerializer, 
    KYCPhotoSignatureSerializer, 
    KYCProfileSerializer
)


def _get_customer_name(user, profile):
    for field in ("full_name", "customer_name", "name"):
        value = getattr(profile, field, "")
        if value:
            return str(value).strip()

    name_parts = [
        str(getattr(profile, field, "") or "").strip()
        for field in ("first_name", "middle_name", "last_name")
    ]
    profile_name = " ".join(part for part in name_parts if part)
    if profile_name:
        return profile_name

    return user.get_full_name().strip() or getattr(user, "username", "")

# view for KYC profile personal details
class KYCProfileMeView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = get_object_or_404(KYCProfile, user=request.user)
        return Response(KYCProfileSerializer(profile).data, status=status.HTTP_200_OK)

    def post(self, request):
        if KYCProfile.objects.filter(user=request.user).exists():
            return Response(
                {"detail": "KYC profile already exists. Use PATCH to update."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = KYCProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile = serializer.save(user=request.user)
        return Response(KYCProfileSerializer(profile).data, status=status.HTTP_201_CREATED)

    def patch(self, request):
        profile = get_object_or_404(KYCProfile, user=request.user)
        serializer = KYCProfileSerializer(profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        profile = serializer.save(status=KYCProfile.VerificationStatus.PENDING)
        return Response(KYCProfileSerializer(profile).data, status=status.HTTP_200_OK)

# view for KYC address details 
class KYCAddressView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = get_object_or_404(KYCProfile, user=request.user)
        address, _ = KYCAddress.objects.get_or_create(profile=profile)
        return Response(KYCAddressSerializer(address).data, status=status.HTTP_200_OK)

    def _save(self, request):
        profile = get_object_or_404(KYCProfile, user=request.user)
        address, _ = KYCAddress.objects.get_or_create(profile=profile)
        serializer = KYCAddressSerializer(address, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        return self._save(request)

    def patch(self, request):
        return self._save(request)

    put = patch
    

# view for KYC photo and signature
class KYCPhotoSignatureView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        profile = get_object_or_404(KYCProfile, user=request.user)
        media_obj, _ = KYCPhotoSignature.objects.get_or_create(profile=profile)
        return Response(KYCPhotoSignatureSerializer(media_obj).data, status=status.HTTP_200_OK)

    def put(self, request):
        profile = get_object_or_404(KYCProfile, user=request.user)
        media_obj, _ = KYCPhotoSignature.objects.get_or_create(profile=profile)
        serializer = KYCPhotoSignatureSerializer(media_obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    patch = put

# view for KYC documents
class KYCDocumentView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    def get(self, request):
        profile = get_object_or_404(KYCProfile, user=request.user)
        docs, _ = KYCDocument.objects.get_or_create(profile=profile)
        return Response(
            KYCDocumentSerializer(docs, context={"profile": profile}).data,
            status=status.HTTP_200_OK,
        )

    def _save_documents(self, request):
        profile = get_object_or_404(KYCProfile, user=request.user)
        docs, _ = KYCDocument.objects.get_or_create(profile=profile)
        serializer = KYCDocumentSerializer(
            docs,
            data=request.data,
            partial=True,
            context={"profile": profile},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        return self._save_documents(request)

    def patch(self, request):
        return self._save_documents(request)

    put = patch

class KYCDeclarationView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = get_object_or_404(KYCProfile, user=request.user)
        declaration, _ = KYCDeclaration.objects.get_or_create(profile=profile)

        customer_name = _get_customer_name(request.user, profile)
        if customer_name and declaration.signature_name != customer_name:
            declaration.signature_name = customer_name
            declaration.save(update_fields=["signature_name", "updated_at"])

        data = KYCDeclarationSerializer(
            declaration,
            context={"request": request, "profile": profile},
        ).data
        return Response(data, status=status.HTTP_200_OK)

    def _save(self, request):
        profile = get_object_or_404(KYCProfile, user=request.user)
        declaration, _ = KYCDeclaration.objects.get_or_create(profile=profile)
        serializer = KYCDeclarationSerializer(
            declaration,
            data=request.data,
            partial=True,
            context={"request": request, "profile": profile},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(
            {
                "declaration": serializer.data,
                "next_step": "view",
                "redirect_to": "/kyc/view",
            },
            status=status.HTTP_200_OK,
        )

    def post(self, request):
        return self._save(request)

    def patch(self, request):
        return self._save(request)

    put = patch

class KYCPreviewView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile = get_object_or_404(KYCProfile, user=request.user)
        address = KYCAddress.objects.filter(profile=profile).first()
        media = KYCPhotoSignature.objects.filter(profile=profile).first()
        documents = KYCDocument.objects.filter(profile=profile).first()
        declaration = KYCDeclaration.objects.filter(profile=profile).first()

        return Response(
            {
                "profile": KYCProfileSerializer(profile).data,
                "address": KYCAddressSerializer(address).data if address else None,
                "media": KYCPhotoSignatureSerializer(media).data if media else None,
                "documents": KYCDocumentSerializer(documents).data if documents else None,
                "declaration": (
                    KYCDeclarationSerializer(declaration).data if declaration else None
                ),
            },
            status=status.HTTP_200_OK,
        )