
from decimal import Decimal

from django import forms

from .models import (
    Patient,
    Doctor,
    Appointment,
    MedicalRecord,
    Bill,
    Medicine,
    LabTest,
    Staff,
    StaffRegistrationRequest,
)


class PatientRegistrationForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = [
            'first_name',
            'last_name',
            'date_of_birth',
            'gender',
            'phone',
            'email',
            'address',
            'emergency_contact',
        ]

        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter first name',
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter last name',
            }),
            'date_of_birth': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
            }),
            'gender': forms.Select(attrs={
                'class': 'form-control',
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter phone number',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter email address',
            }),
            'address': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
                'placeholder': 'Enter residential address',
            }),
            'emergency_contact': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Name and phone of emergency contact',
            }),
        }

        labels = {
            'date_of_birth': 'Date of Birth',
            'emergency_contact': 'Emergency Contact',
        }


class DoctorRegistrationForm(forms.ModelForm):
    class Meta:
        model = Doctor
        fields = [
            'first_name',
            'last_name',
            'specialization',
            'phone',
            'email',
            'address',
        ]

        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'specialization': forms.Select(attrs={
                'class': 'form-control',
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
            }),
            'address': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
        }


class AppointmentForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = [
            'patient',
            'doctor',
            'appointment_date',
            'appointment_time',
            'reason',
            'status',
        ]

        widgets = {
            'patient': forms.Select(attrs={
                'class': 'form-control',
            }),
            'doctor': forms.Select(attrs={
                'class': 'form-control',
            }),
            'appointment_date': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
            }),
            'appointment_time': forms.TimeInput(attrs={
                'class': 'form-control',
                'type': 'time',
            }),
            'reason': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
            'status': forms.Select(attrs={
                'class': 'form-control',
            }),
        }


class MedicalRecordForm(forms.ModelForm):
    class Meta:
        model = MedicalRecord
        fields = [
            'patient',
            'doctor',
            'visit_date',
            'symptoms',
            'diagnosis',
            'treatment',
            'notes',
        ]

        widgets = {
            'visit_date': forms.DateInput(attrs={
                'type': 'date',
                'class': 'form-control',
            }),
            'symptoms': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
            'diagnosis': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
            'treatment': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
        }


class BillForm(forms.ModelForm):
    class Meta:
        model = Bill
        fields = [
            'patient',
            'service',
            'description',
            'total_amount',
            'amount_paid',
            'bill_date',
        ]

        widgets = {
            'service': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
            'total_amount': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0.01',
                'step': '0.01',
            }),
            'amount_paid': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0',
                'step': '0.01',
            }),
            'bill_date': forms.DateInput(attrs={
                'type': 'date',
                'class': 'form-control',
            }),
        }

    def clean(self):
        cleaned_data = super().clean()

        total = cleaned_data.get('total_amount')
        paid = cleaned_data.get('amount_paid')

        if total is not None and total <= Decimal('0'):
            self.add_error(
                'total_amount',
                'The total bill must be greater than zero.'
            )

        if paid is not None and paid < Decimal('0'):
            self.add_error(
                'amount_paid',
                'The amount paid cannot be negative.'
            )

        if total is not None and paid is not None and paid > total:
            self.add_error(
                'amount_paid',
                'The amount paid cannot exceed the total bill.'
            )

        return cleaned_data


class MedicineForm(forms.ModelForm):
    class Meta:
        model = Medicine
        fields = [
            'name',
            'category',
            'batch_number',
            'quantity',
            'unit_price',
            'expiry_date',
            'supplier',
        ]

        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'category': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'batch_number': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'quantity': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0',
            }),
            'unit_price': forms.NumberInput(attrs={
                'class': 'form-control',
                'min': '0',
                'step': '0.01',
            }),
            'expiry_date': forms.DateInput(attrs={
                'type': 'date',
                'class': 'form-control',
            }),
            'supplier': forms.TextInput(attrs={
                'class': 'form-control',
            }),
        }


class LabTestForm(forms.ModelForm):
    class Meta:
        model = LabTest
        fields = [
            'patient',
            'doctor',
            'test_name',
            'request_date',
            'status',
            'result',
            'result_date',
            'notes',
        ]

        widgets = {
            'test_name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'request_date': forms.DateInput(attrs={
                'type': 'date',
                'class': 'form-control',
            }),
            'status': forms.Select(attrs={
                'class': 'form-control',
            }),
            'result': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
            }),
            'result_date': forms.DateInput(attrs={
                'type': 'date',
                'class': 'form-control',
            }),
            'notes': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
        }


class StaffForm(forms.ModelForm):
    class Meta:
        model = Staff
        fields = [
            'first_name',
            'last_name',
            'role',
            'phone',
            'email',
            'address',
            'date_employed',
        ]

        widgets = {
            'first_name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'last_name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'role': forms.Select(attrs={
                'class': 'form-control',
            }),
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'email': forms.EmailInput(attrs={
                'class': 'form-control',
            }),
            'address': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
            'date_employed': forms.DateInput(attrs={
                'type': 'date',
                'class': 'form-control',
            }),
        }


class StaffRegistrationRequestForm(forms.ModelForm):
    class Meta:
        model = StaffRegistrationRequest
        fields = [
            'username',
            'first_name',
            'last_name',
            'email',
            'phone',
            'requested_role',
            'specialization',
            'address',
        ]

        widgets = {
            'username': forms.TextInput(attrs={
                'placeholder': 'Choose a username',
                'class': 'form-control',
            }),
            'first_name': forms.TextInput(attrs={
                'placeholder': 'Enter first name',
                'class': 'form-control',
            }),
            'last_name': forms.TextInput(attrs={
                'placeholder': 'Enter last name',
                'class': 'form-control',
            }),
            'email': forms.EmailInput(attrs={
                'placeholder': 'Enter email address',
                'class': 'form-control',
            }),
            'phone': forms.TextInput(attrs={
                'placeholder': 'Enter phone number',
                'class': 'form-control',
            }),
            'requested_role': forms.Select(attrs={
                'class': 'form-control',
            }),
            'specialization': forms.TextInput(attrs={
                'placeholder': 'e.g. Cardiology (doctors only)',
                'class': 'form-control',
            }),
            'address': forms.Textarea(attrs={
                'placeholder': 'Enter your address',
                'class': 'form-control',
                'rows': 3,
            }),
        }

    def clean_username(self):
        username = self.cleaned_data['username'].strip()

        User = __import__(
            'django.contrib.auth',
            fromlist=['get_user_model']
        ).get_user_model()

        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(
                'This username is already registered.'
            )

        return username

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()

        User = __import__(
            'django.contrib.auth',
            fromlist=['get_user_model']
        ).get_user_model()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                'This email is already associated with an account.'
            )

        return email

from django import forms
from django.forms import inlineformset_factory

from .models import (
    Prescription,
    PrescriptionItem,
)

class PrescriptionForm(forms.ModelForm):

    class Meta:
        model = Prescription
        fields = ['patient', 'notes']

        widgets = {
            'patient': forms.Select(
                attrs={'class': 'form-control'}
            ),
            'notes': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 3,
                    'placeholder': 'Additional prescription notes'
                }
            ),
        }

class PrescriptionItemForm(forms.ModelForm):

    class Meta:
        model = PrescriptionItem
        fields = [
            'medicine',
            'dosage',
            'frequency',
            'duration',
            'quantity',
            'instructions',
        ]

        widgets = {
            'medicine': forms.Select(
                attrs={'class': 'form-control'}
            ),
            'dosage': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'placeholder': 'Enter prescribed dosage'
                }
            ),
            'frequency': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'placeholder': 'Enter prescribed frequency'
                }
            ),
            'duration': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'placeholder': 'Enter prescribed duration'
                }
            ),
            'quantity': forms.NumberInput(
                attrs={
                    'class': 'form-control',
                    'min': '1'
                }
            ),
            'instructions': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 2,
                    'placeholder': 'Additional instructions'
                }
            ),
        }

PrescriptionItemFormSet = inlineformset_factory(
    Prescription,
    PrescriptionItem,
    form=PrescriptionItemForm,
    extra=1,
    can_delete=True,
    min_num=1,
    validate_min=True
)