import re
from rest_framework import serializers
from .models import (
    KYCAddress,
    KYCDeclaration,
    KYCDocument,
    KYCPhotoSignature,
    KYCProfile,
)

def _get_customer_name(user, profile=None) -> str:
    for obj in (user, profile):
        if obj is None:
            continue
        for attr in ("full_name", "name"):
            val = getattr(obj, attr, None)
            if isinstance(val, str) and val.strip():
                return val.strip()
        get_full = getattr(obj, "get_full_name", None)
        if callable(get_full):
            val = (get_full() or "").strip()
            if val:
                return val
    return ""



# serializer for personal details
class KYCProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = KYCProfile
        fields = [
            "id",
            "branch",
            "submitted_date",
            "customer_type",
            "full_name",
            "father_name",
            "mother_name",
            "gender",
            "occupation",
            "monthly_income",
            "marital_status",
            "spouse_name",
            "religion",
            "caste_category",
            "caste_detail",
            "landline_number",
            "mobile_primary",
            "mobile_secondary",
            "remarks",
            "rejection_reason",
            "status",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "status",
            "rejection_reason",
            "updated_at",
        ]

    def validate(self, attrs):
        marital_status = attrs.get(
            "marital_status",
            getattr(self.instance, "marital_status", ""),
        )
        spouse_name = attrs.get(
            "spouse_name",
            getattr(self.instance, "spouse_name", ""),
        )
        if marital_status == KYCProfile.MaritalStatus.MARRIED and not (spouse_name or "").strip():
            raise serializers.ValidationError(
                {"spouse_name": "Spouse name is required when married."}
            )
        return attrs
    
    def _validate_mobile(self, value, field_label):
        cleaned = re.sub(r"[\s\-()]", "", (value or ""))
        if not cleaned:
            return cleaned

        if not re.fullmatch(r"\+91[6-9]\d{9}", cleaned):
            raise serializers.ValidationError(
                f"{field_label} must start with +91 followed by a valid 10-digit number (e.g., +919876543210)."
            )
        return cleaned

    def validate_mobile_primary(self, value):
        return self._validate_mobile(value, "Primary mobile number")

    def validate_mobile_secondary(self, value):
        if not (value or "").strip():
            return ""
        return self._validate_mobile(value, "Secondary mobile number")

    
# serializer for address details
PERM_FIELDS = [
    "perm_house_no",
    "perm_house_name",
    "perm_locality",
    "perm_post_office",
    "perm_district",
    "perm_state",
    "perm_pin",
    "perm_local_body",
]

COMM_FIELDS = [
    "comm_house_no",
    "comm_house_name",
    "comm_locality",
    "comm_post_office",
    "comm_district",
    "comm_state",
    "comm_pin",
    "comm_local_body",
]


class KYCAddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = KYCAddress
        fields = [
            "id",
            *PERM_FIELDS,
            "same_as_permanent",
            *COMM_FIELDS,
            "updated_at",
        ]
        read_only_fields = ["id", "updated_at"]

    def validate(self, attrs):
        instance = self.instance
        errors = {}

        same_as_perm = attrs.get(
            "same_as_permanent",
            getattr(instance, "same_as_permanent", False),
        )

        # Require core permanent address fields when saving/updating
        required_perm = [
            "perm_house_name",
            "perm_locality",
            "perm_post_office",
            "perm_district",
            "perm_state",
            "perm_pin",
            "perm_local_body",
        ]
        for field in required_perm:
            val = attrs.get(field, getattr(instance, field, ""))
            if not (val or "").strip():
                errors[field] = "This field is required for Permanent Address."
                

        if same_as_perm:
            for comm_field in COMM_FIELDS:
                attrs[comm_field] = ""
        else:
            required_comm = [
                "comm_house_name",
                "comm_locality",
                "comm_post_office",
                "comm_district",
                "comm_state",
                "comm_pin",
                "comm_local_body",
            ]
            for field in required_comm:
                val = attrs.get(field, getattr(instance, field, ""))
                if not (val or "").strip():
                    errors[field] = (
                        "This field is required when same_as_permanent is false."
                    )
            

        return attrs

    
# serializer for photo and signature
class KYCPhotoSignatureSerializer(serializers.ModelSerializer):
    class Meta:
        model = KYCPhotoSignature
        fields = ["id", "photo", "signature", "updated_at"]
        read_only_fields = ["id", "updated_at"]

    def _validate_image(self, value):
        allowed_extensions = (".jpg", ".jpeg", ".png")
        name = (value.name or "").lower()
        if not name.endswith(allowed_extensions):
            raise serializers.ValidationError("Only JPG, JPEG, and PNG files are allowed.")

        max_bytes = 2 * 1024 * 1024  # 2 MB
        if value.size > max_bytes:
            raise serializers.ValidationError("Image size must be 2 MB or smaller.")
        return value

    def validate_photo(self, value):
        return self._validate_image(value)

    def validate_signature(self, value):
        return self._validate_image(value)

    
# serializer for documents
class KYCDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = KYCDocument
        fields = [
            "id",
            "id_proof_file",
            "address_proof_file",
            "updated_at",
        ]
        read_only_fields = ["id", "updated_at"]

    def _validate_file(self, value):
        allowed_extensions = (".pdf", ".jpg", ".jpeg", ".png")
        name = (value.name or "").lower()
        if not name.endswith(allowed_extensions):
            raise serializers.ValidationError(
                "Only PDF, JPG, JPEG, and PNG files are allowed."
            )

        max_bytes = 5 * 1024 * 1024  # 5 MB
        if value.size is not None and value.size > max_bytes:
            raise serializers.ValidationError("File size must be 5 MB or smaller.")
        return value

    def validate_id_proof_file(self, value):
        return self._validate_file(value)

    def validate_address_proof_file(self, value):
        return self._validate_file(value)

    def validate(self, attrs):
        profile = self.context.get("profile") or getattr(
            self.instance, "profile", None
        )
        id_type = getattr(profile, "id_proof_type", None)

        if attrs.get("id_proof_file") and id_type == "ration_card":
            raise serializers.ValidationError(
                {
                    "id_proof_file": (
                        "Ration card can only be used for address proof, not ID proof."
                    )
                }
            )
        return attrs

class KYCDeclarationSerializer(serializers.ModelSerializer):
    class Meta:
        model = KYCDeclaration
        fields = [
            "id",
            "accepted",
            "date",
            "signature_name",
            "updated_at",
        ]
        read_only_fields = ["id", "signature_name", "updated_at"]

    def validate(self, attrs):
        instance = self.instance
        errors = {}

        accepted = attrs.get("accepted", getattr(instance, "accepted", False))
        if not accepted:
            errors["accepted"] = "You must accept the declaration to submit."

        date = attrs.get("date", getattr(instance, "date", None))
        if date is None:
            errors["date"] = "Declaration date is required."

        request = self.context.get("request")
        user = getattr(request, "user", None)
        profile = self.context.get("profile") or getattr(instance, "profile", None)
        customer_name = _get_customer_name(user, profile)

        if not customer_name:
            errors["signature_name"] = "Customer name is missing from your account."

        if errors:
            raise serializers.ValidationError(errors)

        attrs["signature_name"] = customer_name
        return attrs