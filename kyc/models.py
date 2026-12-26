from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models



def kyc_media_upload_to(instance, filename: str) -> str:
    customer_id = instance.profile.user.customer_id
    return f"kyc/{customer_id}/media/{filename}"


def kyc_proof_upload_to(instance, filename: str) -> str:
    customer_id = instance.profile.user.customer_id
    return f"kyc/{customer_id}/documents/{filename}"

pin_validator = RegexValidator(
    regex=r"^\d{6}$",
    message="PIN code must be a 6-digit number.",
)

india_mobile_validator = RegexValidator(
    regex=r"^\+91[6-9]\d{9}$",
    message="Enter a valid Indian mobile number with +91 followed by 10 digits (e.g., +919876543210).",
)


# model for KYC profile personal details
class KYCProfile(models.Model):
    class CustomerType(models.TextChoices):
        GENERAL_PUBLIC = "general_public", "General Public"
        STUDENT = "student", "Student"
        MINOR = "minor", "Minor"
        OTHERS = "others", "Others"

    class Gender(models.TextChoices):
        MALE = "male", "Male"
        FEMALE = "female", "Female"
        OTHERS = "others", "Others"

    class MaritalStatus(models.TextChoices):
        MARRIED = "married", "Married"
        UNMARRIED = "unmarried", "Unmarried"
        OTHERS = "others", "Others"

    class CasteCategory(models.TextChoices):
        SC = "sc", "SC"
        ST = "st", "ST"
        OBC = "obc", "OBC"
        OTHERS = "others", "Others"

    class VerificationStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="kyc_profile",
    )
    branch = models.CharField(max_length=120)
    submitted_date = models.DateField()
    customer_type = models.CharField(max_length=20, choices=CustomerType.choices)

    full_name = models.CharField(max_length=150)
    father_name = models.CharField(max_length=150)
    mother_name = models.CharField(max_length=150)
    gender = models.CharField(max_length=10, choices=Gender.choices)

    occupation = models.CharField(max_length=120, blank=True)
    monthly_income = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)

    marital_status = models.CharField(max_length=15, choices=MaritalStatus.choices, blank=True)
    spouse_name = models.CharField(max_length=150, blank=True)

    religion = models.CharField(max_length=80, blank=True)
    caste_category = models.CharField(max_length=10, choices=CasteCategory.choices, blank=True)
    caste_detail = models.CharField(max_length=100, blank=True)

    landline_number = models.CharField(max_length=20, blank=True)
    mobile_primary = models.CharField(max_length=15)
    mobile_secondary = models.CharField(max_length=15, blank=True)

    remarks = models.TextField(blank=True)
    rejection_reason = models.TextField(blank=True)

    status = models.CharField(
        max_length=15,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING,
    )
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        for field_name in ("full_name", "father_name", "mother_name", "spouse_name"):
            value = getattr(self, field_name, "")
            setattr(self, field_name, (value or "").strip().upper())
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.user.customer_id} - {self.full_name}"

    mobile_primary = models.CharField(
        max_length=13,
        validators=[india_mobile_validator],
    )
    mobile_secondary = models.CharField(
        max_length=13,
        blank=True,
        validators=[india_mobile_validator],
    )

    
# model for KYC address details
class KYCAddress(models.Model):
    profile = models.OneToOneField(
        "KYCProfile",
        on_delete=models.CASCADE,
        related_name="address",
    )

    # Permanent Address
    perm_house_no = models.CharField(max_length=50, blank=True)
    perm_house_name = models.CharField(max_length=120, blank=True)
    perm_locality = models.CharField(max_length=120, blank=True)
    perm_post_office = models.CharField(max_length=120, blank=True)
    perm_district = models.CharField(max_length=80, blank=True)
    perm_state = models.CharField(max_length=80, blank=True)
    perm_pin = models.CharField(max_length=6, validators=[pin_validator], blank=True)
    perm_local_body = models.CharField(max_length=120, blank=True)

    # Communication Address
    same_as_permanent = models.BooleanField(default=False)
    comm_house_no = models.CharField(max_length=50, blank=True)
    comm_house_name = models.CharField(max_length=120, blank=True)
    comm_locality = models.CharField(max_length=120, blank=True)
    comm_post_office = models.CharField(max_length=120, blank=True)
    comm_district = models.CharField(max_length=80, blank=True)
    comm_state = models.CharField(max_length=80, blank=True)
    comm_pin = models.CharField(max_length=6, validators=[pin_validator], blank=True)
    comm_local_body = models.CharField(max_length=120, blank=True)

    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.profile.user.customer_id} - Address"

# model for KYC photo and signature
class KYCPhotoSignature(models.Model):
    profile = models.OneToOneField(
        "KYCProfile",
        on_delete=models.CASCADE,
        related_name="photo_signature",
    )
    photo = models.ImageField(upload_to=kyc_media_upload_to, blank=True, null=True)
    signature = models.ImageField(upload_to=kyc_media_upload_to, blank=True, null=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.profile.user.customer_id} - Photo & Signature"


# model for KYC documents
class KYCDocument(models.Model):
    class DocumentType(models.TextChoices):
        AADHAAR = "aadhaar", "Aadhaar"
        VOTER_ID = "voter_id", "Voter ID"
        PAN = "pan", "PAN Card"
        PASSPORT = "passport", "Passport"
        RATION_CARD = "ration_card", "Ration Card"
        DRIVING_LICENSE = "driving_license", "Driving Licence"
        OTHERS = "others", "Others"

    profile = models.OneToOneField(
        "KYCProfile",
        on_delete=models.CASCADE,
        related_name="documents",
    )
    id_proof_file = models.FileField(
        upload_to=kyc_proof_upload_to, blank=True, null=True
    )
    address_proof_file = models.FileField(
        upload_to=kyc_proof_upload_to, blank=True, null=True
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.profile.user.customer_id} - Documents"

class KYCDeclaration(models.Model):
    profile = models.OneToOneField(
        "KYCProfile",
        on_delete=models.CASCADE,
        related_name="declaration",
    )
    accepted = models.BooleanField(default=False)
    date = models.DateField(null=True, blank=True)
    signature_name = models.CharField(max_length=120, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.profile.user.customer_id} - Declaration"