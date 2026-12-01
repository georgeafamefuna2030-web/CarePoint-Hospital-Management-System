
import csv
import hashlib
import hmac
import json
import time
import uuid
from django.contrib.auth import get_user_model
from .models import Prescription
from .form import PrescriptionForm, PrescriptionItemFormSet

from datetime import timedelta
from decimal import Decimal
from functools import wraps

from .models import Notification

import requests
from django.contrib.auth import get_user_model
from django.db.models import Q
from django.urls import reverse

from .models import Notification

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import (
    authenticate,
    get_user_model,
    login,
    logout,
)
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Sum, F, DecimalField, ExpressionWrapper
from django.db.models.functions import TruncMonth
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlsafe_base64_decode
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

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
    Payment,
)

from .form import (
    PatientRegistrationForm as PatientProfileForm,
    DoctorRegistrationForm,
    AppointmentForm,
    MedicalRecordForm,
    BillForm,
    MedicineForm,
    LabTestForm,
    StaffForm,
    StaffRegistrationRequestForm,
)

from .patient_registration_form import (
    PatientRegistrationForm as PatientAccountRegistrationForm,
)

from .appointment_request_form import PatientAppointmentRequestForm


User = get_user_model()


# ==========================================================
# ROLE AND PERMISSION HELPERS
# ==========================================================

def get_user_roles(user):
    """
    Return all roles assigned to a user.

    Roles can come from Django Groups, a Doctor profile,
    or a Staff profile.
    """

    roles = set(
        user.groups.values_list('name', flat=True)
    )

    try:
        user.doctor_profile
        roles.add('Doctor')
    except Doctor.DoesNotExist:
        pass

    try:
        staff = user.staff_profile

        if staff.role:
            roles.add(staff.role)

    except Staff.DoesNotExist:
        pass

    return roles


def is_administrator(user):
    return (
        user.is_superuser
        or user.groups.filter(name='Admin').exists()
    )


def role_required(*allowed_roles):
    """
    Restrict individual views to users with specified roles.

    Administrators and superusers can access all protected views.

    Calling role_required() without roles makes a view
    administrator-only.
    """

    def decorator(view_func):

        @login_required(login_url='login')
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):

            user = request.user

            if is_administrator(user):
                return view_func(request, *args, **kwargs)

            if not allowed_roles:
                raise PermissionDenied(
                    'Administrator permission is required.'
                )

            user_roles = get_user_roles(user)

            if user_roles.intersection(allowed_roles):
                return view_func(request, *args, **kwargs)

            raise PermissionDenied(
                'You do not have permission to access this page.'
            )

        return wrapper

    return decorator


# ==========================================================
# MAIN STAFF MANAGEMENT DASHBOARD
# ALL AUTHENTICATED STAFF CAN ACCESS
# ==========================================================


@login_required(login_url='login')
def dashboard(request):

    user = request.user
    roles = set(get_user_roles(user))
    admin = is_administrator(user)

    # Determine department permissions
    can_view_patients = (
        admin or bool(
            roles & {'Doctor', 'Nurse', 'Receptionist'}
        )
    )

    can_view_appointments = (
        admin or bool(
            roles & {'Doctor', 'Nurse', 'Receptionist'}
        )
    )

    can_view_billing = (
        admin or bool(
            roles & {'Accountant', 'Receptionist'}
        )
    )

    can_view_pharmacy = (
        admin or 'Pharmacist' in roles
    )

    can_view_laboratory = (
        admin or bool(
            roles & {'Laboratory Technician', 'Doctor'}
        )
    )

    context = {
    'user_roles': roles,
    'is_administrator': admin,

    'unread_count': Notification.objects.filter(
        recipient=user,
        is_read=False
    ).count(),
}

    # PATIENT STATISTICS
    if can_view_patients:

        context.update({
            'total_patients': Patient.objects.count(),

            'male_patients': Patient.objects.filter(
                gender='Male'
            ).count(),

            'female_patients': Patient.objects.filter(
                gender='Female'
            ).count(),

            'recent_patients': Patient.objects.order_by(
                '-created_at'
            )[:5],
        })

    # APPOINTMENT STATISTICS
    if can_view_appointments:

        context.update({
            'total_appointments': Appointment.objects.count(),

            'pending_appointments': Appointment.objects.filter(
                status='Pending'
            ).count(),

            'approved_appointments': Appointment.objects.filter(
                status='Approved'
            ).count(),
        })

    # DOCTOR-SPECIFIC STATISTICS
    if 'Doctor' in roles:

        try:
            doctor = user.doctor_profile

            context.update({
                'doctor_profile': doctor,

                'doctor_pending_appointments': Appointment.objects.filter(
                    doctor=doctor,
                    status='Pending'
                ).count(),

                'doctor_approved_appointments': Appointment.objects.filter(
                    doctor=doctor,
                    status='Approved'
                ).count(),
            })

        except Doctor.DoesNotExist:
            pass

    # BILLING STATISTICS
    if can_view_billing:

        context.update({
            'total_bills': Bill.objects.count(),

            'unpaid_bills': Bill.objects.filter(
                status='Unpaid'
            ).count(),

            'total_revenue': Payment.objects.filter(
                status='Successful'
            ).aggregate(
                total=Sum('amount')
            )['total'] or Decimal('0.00'),
        })

    # PHARMACY STATISTICS
    if can_view_pharmacy:

        context.update({
            'total_medicines': Medicine.objects.count(),

            'low_stock_medicines': Medicine.objects.filter(
                quantity__lte=10
            ).count(),
        })

    # LABORATORY STATISTICS
    if can_view_laboratory:

        context.update({
            'total_lab_tests': LabTest.objects.count(),

            'pending_lab_tests': LabTest.objects.filter(
                status='Requested'
            ).count(),

            'completed_lab_tests': LabTest.objects.filter(
                status='Completed'
            ).count(),
        })

    # STAFF PROFILE
    try:
        context['staff_profile'] = user.staff_profile

    except Staff.DoesNotExist:
        pass


    # DASHBOARD NOTIFICATION COUNTS

    notifications = {
        'pending_appointments': 0,
        'low_stock_medicines': 0,
        'pending_lab_tests': 0,
        'unpaid_bills': 0,
    }

    if can_view_appointments:
        notifications['pending_appointments'] = (
            Appointment.objects.filter(status='Pending').count()
        )

    if can_view_pharmacy:
        notifications['low_stock_medicines'] = (
            Medicine.objects.filter(quantity__lte=10).count()
        )

    if can_view_laboratory:
        notifications['pending_lab_tests'] = (
            LabTest.objects.filter(status='Requested').count()
        )

    if can_view_billing:
        notifications['unpaid_bills'] = (
            Bill.objects.filter(status='Unpaid').count()
        )

    context['notifications'] = notifications

    return render(
        request,
        'patients/dashboard.html',
        context
    )

# ==========================================================
# PATIENT MANAGEMENT
# ==========================================================

@role_required('Doctor', 'Nurse', 'Receptionist')
def patient_list(request):

    patients = Patient.objects.all().order_by('-created_at')

    search_query = request.GET.get('search', '').strip()

    if search_query:
        patients = patients.filter(
            Q(first_name__icontains=search_query)
            | Q(last_name__icontains=search_query)
            | Q(phone__icontains=search_query)
        )

    return render(
        request,
        'patients/patient_list.html',
        {
            'patients': patients,
            'search_query': search_query,
        }
    )


@role_required('Doctor', 'Nurse', 'Receptionist')
def patient_create(request):

    if request.method == 'POST':
        form = PatientProfileForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Patient registered successfully.'
            )

            return redirect('patient_list')

    else:
        form = PatientProfileForm()

    return render(
        request,
        'patients/patient_form.html',
        {'form': form}
    )


@role_required('Doctor', 'Nurse', 'Receptionist')
def patient_edit(request, pk):

    patient = get_object_or_404(Patient, pk=pk)

    if request.method == 'POST':
        form = PatientProfileForm(
            request.POST,
            instance=patient
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Patient details updated successfully.'
            )

            return redirect('patient_list')

    else:
        form = PatientProfileForm(instance=patient)

    return render(
        request,
        'patients/patient_form.html',
        {
            'form': form,
            'patient': patient,
            'is_edit': True,
        }
    )


@role_required('Doctor', 'Nurse', 'Receptionist')
def patient_delete(request, pk):

    patient = get_object_or_404(Patient, pk=pk)

    if request.method == 'POST':
        patient.delete()

        messages.success(
            request,
            'Patient record deleted successfully.'
        )

        return redirect('patient_list')

    return render(
        request,
        'patients/patient_confirm_delete.html',
        {'patient': patient}
    )


# ==========================================================
# DOCTOR MANAGEMENT - ADMINISTRATORS ONLY
# ==========================================================


@role_required()
def doctor_create(request):

    User = get_user_model()

    if request.method == 'POST':
        form = DoctorRegistrationForm(request.POST)

        if form.is_valid():
            doctor = form.save(commit=False)

            # Find the existing login account using the doctor's email
            user = User.objects.filter(
                email__iexact=doctor.email
            ).first()

            if user is None:
                messages.error(
                    request,
                    'No existing login account matches this doctor email. '
                    'Create the staff login account first.'
                )

                return render(
                    request,
                    'patients/doctor_form.html',
                    {'form': form}
                )

            # Check whether this account already belongs to another doctor
            existing_doctor = Doctor.objects.filter(
                user=user
            ).exclude(pk=doctor.pk).first()

            if existing_doctor:
                messages.error(
                    request,
                    'This login account is already linked to another doctor.'
                )

                return render(
                    request,
                    'patients/doctor_form.html',
                    {'form': form}
                )

            doctor.user = user
            doctor.save()

            messages.success(
                request,
                'Doctor registered and login account linked successfully.'
            )

            return redirect('doctor_list')

    else:
        form = DoctorRegistrationForm()

    return render(
        request,
        'patients/doctor_form.html',
        {'form': form}
    )


@role_required()
def doctor_list(request):

    doctors = Doctor.objects.all().order_by('-created_at')

    search_query = request.GET.get('search', '').strip()

    if search_query:
        doctors = doctors.filter(
            Q(first_name__icontains=search_query)
            | Q(last_name__icontains=search_query)
            | Q(specialization__icontains=search_query)
            | Q(phone__icontains=search_query)
        )

    return render(
        request,
        'patients/doctor_list.html',
        {
            'doctors': doctors,
            'search_query': search_query,
        }
    )


@role_required()
def doctor_edit(request, pk):

    doctor = get_object_or_404(Doctor, pk=pk)

    if request.method == 'POST':
        form = DoctorRegistrationForm(
            request.POST,
            instance=doctor
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Doctor details updated successfully.'
            )

            return redirect('doctor_list')

    else:
        form = DoctorRegistrationForm(instance=doctor)

    return render(
        request,
        'patients/doctor_form.html',
        {
            'form': form,
            'doctor': doctor,
            'is_edit': True,
        }
    )


@role_required()
def doctor_delete(request, pk):

    doctor = get_object_or_404(Doctor, pk=pk)

    if request.method == 'POST':
        doctor.delete()

        messages.success(
            request,
            'Doctor deleted successfully.'
        )

        return redirect('doctor_list')

    return render(
        request,
        'patients/doctor_confirm_delete.html',
        {'doctor': doctor}
    )


# ==========================================================
# APPOINTMENT MANAGEMENT
# ==========================================================

@role_required('Doctor', 'Nurse', 'Receptionist')
def appointment_list(request):

    appointments = Appointment.objects.select_related(
        'patient',
        'doctor'
    ).order_by(
        'appointment_date',
        'appointment_time'
    )

    return render(
        request,
        'patients/appointment_list.html',
        {'appointments': appointments}
    )


@role_required('Doctor', 'Nurse', 'Receptionist')
def appointment_create(request):

    if request.method == 'POST':
        form = AppointmentForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Appointment created successfully.'
            )

            return redirect('appointment_list')

    else:
        form = AppointmentForm()

    return render(
        request,
        'patients/appointment_form.html',
        {'form': form}
    )

@require_POST
@role_required('Doctor', 'Nurse', 'Receptionist')
def appointment_update_status(request, pk):

    appointment = get_object_or_404(
        Appointment.objects.select_related(
            'patient',
            'user'
        ),
        pk=pk
    )

    new_status = request.POST.get('status')

    allowed_statuses = [
        choice[0]
        for choice in Appointment.STATUS_CHOICES
    ]

    if new_status not in allowed_statuses:
        messages.error(
            request,
            'Invalid appointment status.'
        )
        return redirect('appointment_list')

    old_status = appointment.status

    if old_status != new_status:

        appointment.status = new_status

        appointment.save(
            update_fields=['status']
        )

        # Find the patient's account
        client = appointment.user

        if not client:
            client = getattr(
                appointment.patient,
                'user',
                None
            )

        # Send notification to the patient
        if client and client.is_active:

            send_appointment_notification(
                appointment=appointment,
                recipients=get_user_model().objects.filter(
                    pk=client.pk
                ),
                title='Appointment Status Updated',
                message=(
                    f'Your appointment scheduled for '
                    f'{appointment.appointment_date} at '
                    f'{appointment.appointment_time} '
                    f'has been {new_status.lower()}.'
                ),
                link=reverse('patient_dashboard')
            )

        messages.success(
            request,
            'Appointment status updated successfully.'
        )

    else:
        messages.info(
            request,
            'This appointment already has that status.'
        )

    return redirect('appointment_list')

@role_required('Doctor', 'Nurse', 'Receptionist')
def appointment_edit(request, pk):

    appointment = get_object_or_404(
        Appointment,
        pk=pk
    )

    if request.method == 'POST':
        form = AppointmentForm(
            request.POST,
            instance=appointment
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Appointment updated successfully.'
            )

            return redirect('appointment_list')

    else:
        form = AppointmentForm(instance=appointment)

    return render(
        request,
        'patients/appointment_form.html',
        {
            'form': form,
            'appointment': appointment,
            'is_edit': True,
        }
    )


@role_required('Doctor', 'Nurse', 'Receptionist')
def appointment_delete(request, pk):

    appointment = get_object_or_404(
        Appointment,
        pk=pk
    )

    if request.method == 'POST':
        appointment.delete()

        messages.success(
            request,
            'Appointment deleted successfully.'
        )

        return redirect('appointment_list')

    return render(
        request,
        'patients/appointment_confirm_delete.html',
        {'appointment': appointment}
    )


# ==========================================================
# MEDICAL RECORD MANAGEMENT
# ==========================================================

@role_required('Doctor', 'Nurse')
def medical_record_list(request):

    records = MedicalRecord.objects.select_related(
        'patient',
        'doctor'
    ).order_by('-visit_date')

    query = request.GET.get('q', '').strip()

    if query:
        records = records.filter(
            Q(patient__first_name__icontains=query)
            | Q(patient__last_name__icontains=query)
        )

    return render(
        request,
        'patients/medical_record_list.html',
        {
            'records': records,
            'query': query,
        }
    )

@login_required(login_url='patient_login')
def patient_medical_records(request):

    patient = get_object_or_404(
        Patient,
        user=request.user
    )

    records = MedicalRecord.objects.filter(
        patient=patient
    ).select_related(
        'doctor'
    ).order_by('-visit_date')

    return render(
        request,
        'patients/patient_medical_records.html',
        {
            'patient': patient,
            'records': records,
        }
    )

@role_required('Doctor', 'Nurse')
def medical_record_create(request):

    if request.method == 'POST':
        form = MedicalRecordForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Medical record added successfully.'
            )

            return redirect('medical_record_list')

    else:
        form = MedicalRecordForm()

    return render(
        request,
        'patients/medical_record_form.html',
        {'form': form}
    )


@role_required('Doctor', 'Nurse')
def medical_record_edit(request, pk):

    record = get_object_or_404(
        MedicalRecord,
        pk=pk
    )

    if request.method == 'POST':
        form = MedicalRecordForm(
            request.POST,
            instance=record
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Medical record updated successfully.'
            )

            return redirect('medical_record_list')

    else:
        form = MedicalRecordForm(instance=record)

    return render(
        request,
        'patients/medical_record_form.html',
        {
            'form': form,
            'record': record,
        }
    )


@role_required('Doctor', 'Nurse')
def medical_record_delete(request, pk):

    record = get_object_or_404(
        MedicalRecord,
        pk=pk
    )

    if request.method == 'POST':
        record.delete()

        messages.success(
            request,
            'Medical record deleted successfully.'
        )

        return redirect('medical_record_list')

    return render(
        request,
        'patients/medical_record_confirm_delete.html',
        {'record': record}
    )


# ==========================================================
# BILLING MANAGEMENT
# ==========================================================

@role_required('Accountant', 'Receptionist')
def bill_list(request):

    bills = Bill.objects.select_related(
        'patient'
    ).order_by('-bill_date')

    query = request.GET.get('q', '').strip()

    if query:
        bills = bills.filter(
            Q(patient__first_name__icontains=query)
            | Q(patient__last_name__icontains=query)
            | Q(service__icontains=query)
        )

    return render(
        request,
        'patients/bill_list.html',
        {
            'bills': bills,
            'query': query,
        }
    )


@role_required('Accountant', 'Receptionist')
def bill_create(request):

    if request.method == 'POST':
        form = BillForm(request.POST)

        if form.is_valid():
            bill = form.save(commit=False)
            bill.update_status(save=False)
            bill.save()

            messages.success(
                request,
                'Bill created successfully.'
            )

            return redirect('bill_list')

    else:
        form = BillForm()

    return render(
        request,
        'patients/bill_form.html',
        {'form': form}
    )


@role_required('Accountant', 'Receptionist')
def bill_edit(request, pk):

    bill = get_object_or_404(Bill, pk=pk)

    if request.method == 'POST':
        form = BillForm(
            request.POST,
            instance=bill
        )

        if form.is_valid():
            bill = form.save(commit=False)
            bill.update_status(save=False)
            bill.save()

            messages.success(
                request,
                'Bill updated successfully.'
            )

            return redirect('bill_list')

    else:
        form = BillForm(instance=bill)

    return render(
        request,
        'patients/bill_form.html',
        {
            'form': form,
            'bill': bill,
        }
    )


@role_required('Accountant', 'Receptionist')
def bill_delete(request, pk):

    bill = get_object_or_404(Bill, pk=pk)

    if request.method == 'POST':
        bill.delete()

        messages.success(
            request,
            'Bill deleted successfully.'
        )

        return redirect('bill_list')

    return render(
        request,
        'patients/bill_confirm_delete.html',
        {'bill': bill}
    )


# ==========================================================
# PHARMACY MANAGEMENT
# ==========================================================

@role_required('Pharmacist')
def medicine_list(request):

    medicines = Medicine.objects.all().order_by('name')

    query = request.GET.get('q', '').strip()

    if query:
        medicines = medicines.filter(
            Q(name__icontains=query)
            | Q(category__icontains=query)
            | Q(batch_number__icontains=query)
        )

    return render(
        request,
        'patients/medicine_list.html',
        {
            'medicines': medicines,
            'query': query,
            'today': timezone.localdate(),
        }
    )


@role_required('Pharmacist')
def medicine_create(request):

    if request.method == 'POST':
        form = MedicineForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Medicine added successfully.'
            )

            return redirect('medicine_list')

    else:
        form = MedicineForm()

    return render(
        request,
        'patients/medicine_form.html',
        {'form': form}
    )


@role_required('Pharmacist')
def medicine_edit(request, pk):

    medicine = get_object_or_404(
        Medicine,
        pk=pk
    )

    if request.method == 'POST':
        form = MedicineForm(
            request.POST,
            instance=medicine
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Medicine updated successfully.'
            )

            return redirect('medicine_list')

    else:
        form = MedicineForm(instance=medicine)

    return render(
        request,
        'patients/medicine_form.html',
        {
            'form': form,
            'medicine': medicine,
        }
    )


@role_required('Pharmacist')
def medicine_delete(request, pk):

    medicine = get_object_or_404(
        Medicine,
        pk=pk
    )

    if request.method == 'POST':
        medicine.delete()

        messages.success(
            request,
            'Medicine deleted successfully.'
        )

        return redirect('medicine_list')

    return render(
        request,
        'patients/medicine_confirm_delete.html',
        {'medicine': medicine}
    )


# ==========================================================
# LABORATORY MANAGEMENT
# ==========================================================

@role_required('Laboratory Technician', 'Doctor')
def lab_test_list(request):

    tests = LabTest.objects.select_related(
        'patient',
        'doctor'
    ).order_by('-request_date')

    query = request.GET.get('q', '').strip()

    if query:
        tests = tests.filter(
            Q(test_name__icontains=query)
            | Q(patient__first_name__icontains=query)
            | Q(patient__last_name__icontains=query)
        )

    return render(
        request,
        'patients/lab_test_list.html',
        {
            'tests': tests,
            'query': query,
        }
    )


@role_required('Laboratory Technician', 'Doctor')
def lab_test_create(request):

    if request.method == 'POST':
        form = LabTestForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Laboratory test created successfully.'
            )

            return redirect('lab_test_list')

    else:
        form = LabTestForm()

    return render(
        request,
        'patients/lab_test_form.html',
        {'form': form}
    )


@role_required('Laboratory Technician', 'Doctor')
def lab_test_edit(request, pk):

    test = get_object_or_404(
        LabTest,
        pk=pk
    )

    if request.method == 'POST':
        form = LabTestForm(
            request.POST,
            instance=test
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Laboratory test updated successfully.'
            )

            return redirect('lab_test_list')

    else:
        form = LabTestForm(instance=test)

    return render(
        request,
        'patients/lab_test_form.html',
        {
            'form': form,
            'test': test,
        }
    )


@role_required('Laboratory Technician', 'Doctor')
def lab_test_delete(request, pk):

    test = get_object_or_404(
        LabTest,
        pk=pk
    )

    if request.method == 'POST':
        test.delete()

        messages.success(
            request,
            'Laboratory test deleted successfully.'
        )

        return redirect('lab_test_list')

    return render(
        request,
        'patients/lab_test_confirm_delete.html',
        {'test': test}
    )


# ==========================================================
# STAFF MANAGEMENT - ADMINISTRATORS ONLY
# ==========================================================

@role_required()
def staff_list(request):

    staff_members = Staff.objects.select_related(
        'user'
    ).order_by(
        'first_name',
        'last_name'
    )

    query = request.GET.get('q', '').strip()

    if query:
        staff_members = staff_members.filter(
            Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(email__icontains=query)
            | Q(role__icontains=query)
            | Q(phone__icontains=query)
        )

    return render(
        request,
        'patients/staff_list.html',
        {
            'staff_members': staff_members,
            'query': query,
        }
    )


@role_required()
def staff_create(request):

    if request.method == 'POST':
        form = StaffForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Staff member added successfully.'
            )

            return redirect('staff_list')

    else:
        form = StaffForm()

    return render(
        request,
        'patients/staff_form.html',
        {'form': form}
    )


@role_required()
def staff_edit(request, pk):

    staff = get_object_or_404(Staff, pk=pk)

    if request.method == 'POST':
        form = StaffForm(
            request.POST,
            instance=staff
        )

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Staff member updated successfully.'
            )

            return redirect('staff_list')

    else:
        form = StaffForm(instance=staff)

    return render(
        request,
        'patients/staff_form.html',
        {
            'form': form,
            'staff': staff,
        }
    )


@role_required()
def staff_delete(request, pk):

    staff = get_object_or_404(Staff, pk=pk)

    if request.method == 'POST':
        staff.delete()

        messages.success(
            request,
            'Staff member deleted successfully.'
        )

        return redirect('staff_list')

    return render(
        request,
        'patients/staff_confirm_delete.html',
        {'staff': staff}
    )


# ==========================================================
# AUTHENTICATION
# ALL STAFF LOGIN TO THE CENTRAL DASHBOARD
# ==========================================================

def login_view(request):

    if request.user.is_authenticated:
        return redirect('role_redirect')

    if request.method == 'POST':

        username = request.POST.get(
            'username', ''
        ).strip()

        password = request.POST.get(
            'password', ''
        )

        user = authenticate(
            request,
            username=username,
            password=password
        )
        if user is not None:

            # Check whether this account belongs to a patient only
            is_patient = hasattr(user, 'patient_profile')

            is_staff_account = (
                user.is_superuser
                or is_administrator(user)
                or bool(get_user_roles(user))
            )

            if is_patient and not is_staff_account:
                messages.error(
                    request,
                    'Patient accounts cannot access the staff login page. '
                    'Please use the patient login page.'
                )
                return redirect('login')

            login(request, user)
            return redirect('role_redirect')
        messages.error(
            request,
            'Invalid username or password.'
        )

    return render(
        request,
        'patients/login.html'
    )


@require_POST
@login_required(login_url='login')
def logout_view(request):

    logout(request)

    messages.success(
        request,
        'You have logged out successfully.'
    )

    return redirect('login')


def register_view(request):

    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = UserCreationForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Registration successful. You can now log in.'
            )

            return redirect('login')

    else:
        form = UserCreationForm()

    return render(
        request,
        'patients/register.html',
        {'form': form}
    )


# ==========================================================
# STAFF REGISTRATION APPLICATION
# ==========================================================

def staff_registration_view(request):

    if request.user.is_authenticated:
        messages.info(
            request,
            'Please log out before submitting a staff application.'
        )

        return redirect('dashboard')

    if request.method == 'POST':
        form = StaffRegistrationRequestForm(request.POST)

        if form.is_valid():
            application = form.save(commit=False)
            application.status = 'Pending'
            application.save()

            messages.success(
                request,
                'Your staff application has been submitted. '
                'An administrator must approve it before staff access '
                'can be granted.'
            )

            return redirect('login')

    else:
        form = StaffRegistrationRequestForm()

    return render(
        request,
        'patients/staff_registration.html',
        {'form': form}
    )


# ==========================================================
# STAFF PASSWORD SETUP
# ==========================================================

def staff_password_setup_view(request, uid, token):

    try:
        user_id = urlsafe_base64_decode(uid).decode()
        user = User.objects.get(pk=user_id)

    except (
        ValueError,
        TypeError,
        OverflowError,
        User.DoesNotExist,
    ):
        return render(
            request,
            'patients/password_setup_invalid.html',
            status=400,
        )

    application = StaffRegistrationRequest.objects.filter(
        username=user.username,
        status='Approved',
    ).first()

    if not application or not application.invitation_sent_at:
        return render(
            request,
            'patients/password_setup_invalid.html',
            status=400,
        )

    if timezone.now() > (
        application.invitation_sent_at + timedelta(hours=24)
    ):
        return render(
            request,
            'patients/password_setup_invalid.html',
            status=400,
        )

    if not default_token_generator.check_token(user, token):
        return render(
            request,
            'patients/password_setup_invalid.html',
            status=400,
        )

    if request.method == 'POST':

        password1 = request.POST.get('password1', '')
        password2 = request.POST.get('password2', '')

        if password1 != password2:
            return render(
                request,
                'patients/password_setup.html',
                {
                    'error': 'The passwords do not match.',
                    'uid': uid,
                    'token': token,
                },
            )

        try:
            validate_password(password1, user=user)

        except ValidationError as error:
            return render(
                request,
                'patients/password_setup.html',
                {
                    'error': ' '.join(error.messages),
                    'uid': uid,
                    'token': token,
                },
            )

        user.set_password(password1)
        user.save(update_fields=['password'])

        application.invitation_sent_at = None
        application.save(
            update_fields=['invitation_sent_at']
        )

        return render(
            request,
            'patients/password_setup_success.html',
        )

    return render(
        request,
        'patients/password_setup.html',
        {
            'uid': uid,
            'token': token,
        }
    )


# ==========================================================
# NURSE MANAGEMENT - ADMINISTRATORS ONLY
# ==========================================================

@role_required()
def nurse_list(request):

    nurses = User.objects.filter(
        groups__name='Nurse',
        is_active=True,
    ).distinct().order_by(
        'first_name',
        'last_name'
    )

    query = request.GET.get('q', '').strip()

    if query:
        nurses = nurses.filter(
            Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(username__icontains=query)
            | Q(email__icontains=query)
        ).distinct()

    return render(
        request,
        'patients/nurse_list.html',
        {
            'nurses': nurses,
            'query': query,
        }
    )


@role_required()
def nurse_detail(request, pk):

    nurse = get_object_or_404(
        User,
        pk=pk,
        groups__name='Nurse',
        is_active=True,
    )

    return render(
        request,
        'patients/nurse_detail.html',
        {'nurse': nurse}
    )


@role_required()
def nurse_edit(request, pk):

    nurse = get_object_or_404(
        User,
        pk=pk,
        groups__name='Nurse',
    )

    if request.method == 'POST':

        first_name = request.POST.get(
            'first_name', ''
        ).strip()

        last_name = request.POST.get(
            'last_name', ''
        ).strip()

        email = request.POST.get(
            'email', ''
        ).strip()

        if not first_name or not last_name or not email:
            messages.error(
                request,
                'First name, last name, and email are required.'
            )

        elif User.objects.filter(
            email__iexact=email
        ).exclude(pk=nurse.pk).exists():

            messages.error(
                request,
                'Another account already uses this email.'
            )

        else:
            nurse.first_name = first_name
            nurse.last_name = last_name
            nurse.email = email

            nurse.save(
                update_fields=[
                    'first_name',
                    'last_name',
                    'email',
                ]
            )

            messages.success(
                request,
                'Nurse profile updated successfully.'
            )

            return redirect(
                'nurse_detail',
                pk=nurse.pk
            )

    return render(
        request,
        'patients/nurse_edit.html',
        {'nurse': nurse}
    )


# ==========================================================
# PAYSTACK PAYMENT INITIALIZATION
# ==========================================================

@require_POST
@role_required('Accountant', 'Receptionist')
def initialize_paystack_payment(request, bill_id):

    bill = get_object_or_404(Bill, pk=bill_id)
    bill.refresh_from_db()

    amount = bill.balance

    if amount <= Decimal('0'):
        messages.warning(
            request,
            'This bill has already been fully paid.'
        )

        return redirect('bill_list')

    secret_key = getattr(
        settings,
        'PAYSTACK_SECRET_KEY',
        ''
    )

    if not secret_key:
        messages.error(
            request,
            'Paystack test credentials are required.'
        )

        return redirect('bill_list')

    email = bill.patient.email

    if not email:
        messages.error(
            request,
            'This patient does not have an email address.'
        )

        return redirect('bill_list')

    existing_pending = Payment.objects.filter(
        bill=bill,
        status='Pending'
    ).exists()

    if existing_pending:
        messages.warning(
            request,
            'A payment is already awaiting confirmation for this bill.'
        )

        return redirect('bill_list')

    reference = f'CAREPOINT-{uuid.uuid4().hex}'

    amount_in_kobo = int(
        amount * Decimal('100')
    )

    payload = {
        'email': email,
        'amount': amount_in_kobo,
        'currency': 'NGN',
        'reference': reference,
        'callback_url': request.build_absolute_uri(
            reverse('paystack_callback')
        ),
        'metadata': {
            'bill_id': bill.id,
            'patient_id': bill.patient.id,
        }
    }

    headers = {
        'Authorization': f'Bearer {secret_key}',
        'Content-Type': 'application/json',
    }

    base_url = getattr(
        settings,
        'PAYSTACK_BASE_URL',
        'https://api.paystack.co'
    )

    try:
        response = requests.post(
            f'{base_url}/transaction/initialize',
            json=payload,
            headers=headers,
            timeout=30,
        )

        response.raise_for_status()
        result = response.json()

        if not isinstance(result, dict):
            raise ValueError('Invalid Paystack response.')

        payment_data = result.get('data')

        if (
            not result.get('status')
            or not isinstance(payment_data, dict)
        ):
            raise ValueError('Payment initialization failed.')

        authorization_url = payment_data.get(
            'authorization_url'
        )

        if (
            not isinstance(authorization_url, str)
            or not authorization_url.startswith(
                'https://checkout.paystack.com/'
            )
            or payment_data.get('reference') != reference
        ):
            raise ValueError(
                'Invalid Paystack checkout response.'
            )

        Payment.objects.create(
            bill=bill,
            reference=reference,
            amount=amount,
            payment_method='Paystack',
            status='Pending',
        )

        return redirect(authorization_url)

    except requests.RequestException:
        messages.error(
            request,
            'Unable to connect to Paystack. Please try again.'
        )

    except (ValueError, KeyError, TypeError):
        messages.error(
            request,
            'Paystack returned an invalid payment response.'
        )

    return redirect('bill_list')


# ==========================================================
# RECORD VERIFIED PAYSTACK PAYMENT
# ==========================================================

def record_successful_payment(reference, verified_data):

    if not isinstance(verified_data, dict):
        return False, 'Invalid payment verification data.'

    try:
        with transaction.atomic():

            payment = Payment.objects.select_for_update().get(
                reference=reference
            )

            bill = Bill.objects.select_for_update().get(
                pk=payment.bill_id
            )

            expected_amount = int(
                payment.amount * Decimal('100')
            )

            if verified_data.get('reference') != payment.reference:
                return False, 'Payment reference does not match.'

            if verified_data.get('amount') != expected_amount:
                return False, 'Payment amount does not match.'

            if verified_data.get('currency') != 'NGN':
                return False, 'Payment currency does not match.'

            if verified_data.get('status') != 'success':
                return False, 'Payment has not been confirmed.'

            if payment.status == 'Successful':
                return True, 'Payment has already been recorded.'

            if payment.status != 'Pending':
                return False, 'Payment is not eligible for recording.'

            if payment.amount <= 0:
                return False, 'Invalid payment amount.'

            if payment.amount > bill.balance:
                return False, 'Payment exceeds outstanding bill balance.'

            payment.status = 'Successful'
            payment.paid_at = timezone.now()

            payment.save(
                update_fields=[
                    'status',
                    'paid_at',
                ]
            )

            bill.amount_paid += payment.amount
            bill.update_status(save=False)

            bill.save(
                update_fields=[
                    'amount_paid',
                    'status',
                ]
            )

        return True, 'Payment successfully recorded.'

    except Payment.DoesNotExist:
        return False, 'Payment record not found.'

    except Bill.DoesNotExist:
        return False, 'Associated bill not found.'


# ==========================================================
# PAYSTACK CALLBACK
# ==========================================================

@require_GET
@role_required('Accountant', 'Receptionist')
def paystack_callback(request):

    reference = request.GET.get(
        'reference', ''
    ).strip()

    if not reference:
        messages.error(
            request,
            'Payment reference is missing.'
        )

        return redirect('bill_list')

    secret_key = getattr(
        settings,
        'PAYSTACK_SECRET_KEY',
        ''
    )

    if not secret_key:
        messages.error(
            request,
            'Paystack is not configured.'
        )

        return redirect('bill_list')

    headers = {
        'Authorization': f'Bearer {secret_key}',
        'Content-Type': 'application/json',
    }

    base_url = getattr(
        settings,
        'PAYSTACK_BASE_URL',
        'https://api.paystack.co'
    )

    try:
        response = requests.get(
            f'{base_url}/transaction/verify/{reference}',
            headers=headers,
            timeout=30,
        )

        response.raise_for_status()
        result = response.json()

    except requests.RequestException:
        messages.error(
            request,
            'Unable to verify payment. Please try again.'
        )

        return redirect('bill_list')

    except ValueError:
        messages.error(
            request,
            'Invalid response received from Paystack.'
        )

        return redirect('bill_list')

    if not isinstance(result, dict):
        messages.error(
            request,
            'Unexpected Paystack response.'
        )

        return redirect('bill_list')

    data = result.get('data')

    if (
        not result.get('status')
        or not isinstance(data, dict)
        or data.get('status') != 'success'
    ):
        messages.error(
            request,
            'Paystack has not confirmed this payment as successful.'
        )

        return redirect('bill_list')

    success, message = record_successful_payment(
        reference,
        data
    )

    if success:
        messages.success(request, message)
    else:
        messages.error(request, message)

    return redirect('bill_list')


# ==========================================================
# PAYSTACK WEBHOOK
# ==========================================================

@csrf_exempt
@require_POST
def paystack_webhook(request):

    raw_body = request.body

    signature_header = request.headers.get(
        'Paystack-Signature',
        ''
    )

    if signature_header:

        webhook_secret = getattr(
            settings,
            'PAYSTACK_WEBHOOK_SECRET',
            ''
        )

        if not webhook_secret:
            return HttpResponse(status=503)

        try:
            timestamp = None
            signatures = []

            for part in signature_header.split(','):
                part = part.strip()

                if part.startswith('t='):
                    timestamp = part[2:]

                elif part.startswith('v1='):
                    signature_value = part[3:]

                    if ':' not in signature_value:
                        return HttpResponse(status=401)

                    key_id, signature_hash = signature_value.split(
                        ':', 1
                    )

                    if not key_id.startswith('whk_'):
                        return HttpResponse(status=401)

                    if (
                        len(signature_hash) != 128
                        or any(
                            char not in '0123456789abcdef'
                            for char in signature_hash
                        )
                    ):
                        return HttpResponse(status=401)

                    signatures.append(signature_hash)

            if not timestamp or not signatures:
                return HttpResponse(status=401)

            timestamp_int = int(timestamp)

            if abs(time.time() - timestamp_int) > 300:
                return HttpResponse(status=401)

            signed_payload = (
                timestamp.encode('utf-8')
                + b'.'
                + raw_body
            )

            expected_signature = hmac.new(
                webhook_secret.encode('utf-8'),
                signed_payload,
                hashlib.sha512
            ).hexdigest()

            valid_signature = any(
                hmac.compare_digest(
                    expected_signature,
                    received_signature
                )
                for received_signature in signatures
            )

        except (ValueError, TypeError):
            return HttpResponse(status=401)

    else:

        legacy_signature = request.headers.get(
            'X-Paystack-Signature',
            ''
        )

        secret_key = getattr(
            settings,
            'PAYSTACK_SECRET_KEY',
            ''
        )

        if not secret_key or not legacy_signature:
            return HttpResponse(status=401)

        expected_signature = hmac.new(
            secret_key.encode('utf-8'),
            raw_body,
            hashlib.sha512
        ).hexdigest()

        valid_signature = hmac.compare_digest(
            expected_signature,
            legacy_signature
        )

    if not valid_signature:
        return HttpResponse(status=401)

    try:
        event = json.loads(
            raw_body.decode('utf-8')
        )

    except (ValueError, UnicodeDecodeError):
        return HttpResponse(status=400)

    if not isinstance(event, dict):
        return HttpResponse(status=400)

    if event.get('event') != 'charge.success':
        return HttpResponse(status=200)

    data = event.get('data')

    if not isinstance(data, dict):
        return HttpResponse(status=400)

    reference = data.get('reference')

    if not reference or data.get('status') != 'success':
        return HttpResponse(status=400)

    secret_key = getattr(
        settings,
        'PAYSTACK_SECRET_KEY',
        ''
    )

    if not secret_key:
        return HttpResponse(status=503)

    headers = {
        'Authorization': f'Bearer {secret_key}',
        'Content-Type': 'application/json',
    }

    base_url = getattr(
        settings,
        'PAYSTACK_BASE_URL',
        'https://api.paystack.co'
    )

    try:
        response = requests.get(
            f'{base_url}/transaction/verify/{reference}',
            headers=headers,
            timeout=30,
        )

        response.raise_for_status()
        verification = response.json()

    except requests.RequestException:
        return HttpResponse(status=503)

    except ValueError:
        return HttpResponse(status=400)

    if not isinstance(verification, dict):
        return HttpResponse(status=400)

    verified_data = verification.get('data')

    if (
        not verification.get('status')
        or not isinstance(verified_data, dict)
        or verified_data.get('status') != 'success'
    ):
        return HttpResponse(status=400)

    if (
        verified_data.get('reference') != reference
        or verified_data.get('amount') != data.get('amount')
        or verified_data.get('currency') != data.get('currency')
    ):
        return HttpResponse(status=400)

    success, message = record_successful_payment(
        reference,
        verified_data
    )

    if not success:
        return HttpResponse(
            message,
            status=400
        )

    return HttpResponse(
        'Webhook processed successfully.',
        status=200
    )


# ==========================================================
# PAYSTACK STATUS
# ==========================================================

@role_required('Accountant', 'Receptionist')
def paystack_status(request):

    configured = bool(
        getattr(settings, 'PAYSTACK_PUBLIC_KEY', '')
        and getattr(settings, 'PAYSTACK_SECRET_KEY', '')
    )

    context = {
        'paystack_configured': configured,
        'payment_environment': 'Test Mode',
    }

    return render(
        request,
        'patients/paystack_status.html',
        context
    )


# ==========================================================
# PAYMENT HISTORY
# ==========================================================

@role_required('Accountant', 'Receptionist')
def payment_history(request):

    payments = Payment.objects.select_related(
        'bill',
        'bill__patient'
    ).order_by('-created_at')

    search_query = request.GET.get(
        'search', ''
    ).strip()

    if search_query:
        payments = payments.filter(
            Q(reference__icontains=search_query)
            | Q(bill__patient__first_name__icontains=search_query)
            | Q(bill__patient__last_name__icontains=search_query)
        )

    status_filter = request.GET.get(
        'status', ''
    ).strip()

    if status_filter in [
        'Successful',
        'Pending',
        'Failed',
    ]:
        payments = payments.filter(
            status=status_filter
        )

    paginator = Paginator(payments, 10)

    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'payments': page_obj,
        'page_obj': page_obj,

        'successful_count': Payment.objects.filter(
            status='Successful'
        ).count(),

        'pending_count': Payment.objects.filter(
            status='Pending'
        ).count(),

        'failed_count': Payment.objects.filter(
            status='Failed'
        ).count(),

        'search_query': search_query,
        'status_filter': status_filter,
    }

    return render(
        request,
        'patients/payment_history.html',
        context
    )


# ==========================================================
# EXPORT PAYMENT HISTORY
# ==========================================================

@role_required('Accountant', 'Receptionist')
def export_payment_history(request):

    payments = Payment.objects.select_related(
        'bill',
        'bill__patient'
    ).order_by('-created_at')

    search_query = request.GET.get(
        'search', ''
    ).strip()

    status_filter = request.GET.get(
        'status', ''
    ).strip()

    if search_query:
        payments = payments.filter(
            Q(reference__icontains=search_query)
            | Q(bill__patient__first_name__icontains=search_query)
            | Q(bill__patient__last_name__icontains=search_query)
        )

    if status_filter in [
        'Successful',
        'Pending',
        'Failed',
    ]:
        payments = payments.filter(
            status=status_filter
        )

    response = HttpResponse(
        content_type='text/csv; charset=utf-8'
    )

    response['Content-Disposition'] = (
        'attachment; filename="carepoint_payment_report.csv"'
    )

    response.write('\ufeff')

    writer = csv.writer(response)

    writer.writerow([
        'Patient',
        'Payment Reference',
        'Amount (NGN)',
        'Payment Method',
        'Status',
        'Date',
    ])

    for payment in payments:
        writer.writerow([
            payment.bill.patient,
            payment.reference,
            payment.amount,
            payment.payment_method,
            payment.status,
            timezone.localtime(
                payment.created_at
            ).strftime('%d-%m-%Y %H:%M'),
        ])

    return response


# ==========================================================
# BILLING DASHBOARD
# ==========================================================

@role_required('Accountant', 'Receptionist')
def billing_dashboard(request):

    bill_stats = Bill.objects.aggregate(
        total_bills=Sum('total_amount'),

        total_collected=Sum('amount_paid'),

        outstanding_balance=Sum(
            ExpressionWrapper(
                F('total_amount') - F('amount_paid'),
                output_field=DecimalField(
                    max_digits=14,
                    decimal_places=2
                )
            )
        )
    )

    successful_revenue = Payment.objects.filter(
        status='Successful'
    ).aggregate(
        total=Sum('amount')
    )['total'] or Decimal('0.00')

    monthly_revenue = (
        Payment.objects.filter(
            status='Successful',
            paid_at__isnull=False
        )
        .annotate(month=TruncMonth('paid_at'))
        .values('month')
        .annotate(total=Sum('amount'))
        .order_by('-month')[:12]
    )

    recent_payments = Payment.objects.select_related(
        'bill',
        'bill__patient'
    ).order_by('-created_at')[:10]

    context = {
        'total_bills': (
            bill_stats['total_bills']
            or Decimal('0.00')
        ),

        'total_collected': (
            bill_stats['total_collected']
            or Decimal('0.00')
        ),

        'outstanding_balance': (
            bill_stats['outstanding_balance']
            or Decimal('0.00')
        ),

        'successful_revenue': successful_revenue,
        'monthly_revenue': monthly_revenue,
        'recent_payments': recent_payments,
    }

    return render(
        request,
        'patients/billing_dashboard.html',
        context
    )


# ==========================================================
# PUBLIC WEBSITE
# ==========================================================

def public_home(request):

    return render(
        request,
        'patients/public_home.html'
    )


def public_doctors(request):

    doctors = Doctor.objects.all().order_by('id')

    return render(
        request,
        'patients/public_doctors.html',
        {'doctors': doctors}
    )


# ==========================================================
# PUBLIC PATIENT REGISTRATION
# ==========================================================

def patient_public_register(request):

    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = PatientAccountRegistrationForm(request.POST)

        if form.is_valid():
            form.save()

            messages.success(
                request,
                'Your patient account has been created successfully. '
                'You can now log in.'
            )

            return redirect('patient_login')

    else:
        form = PatientAccountRegistrationForm()

    return render(
        request,
        'patients/patient_public_register.html',
        {'form': form}
    )


# ==========================================================
# PATIENT LOGIN
# ==========================================================

def patient_login(request):

    if request.user.is_authenticated:

        try:
            request.user.patient_profile
            return redirect('patient_dashboard')

        except Patient.DoesNotExist:
            return redirect('dashboard')

    if request.method == 'POST':

        username = request.POST.get(
            'username', ''
        ).strip()

        password = request.POST.get(
            'password', ''
        )

        user = authenticate(
            request,
            username=username,
            password=password
        )

        if user is not None:

            try:
                patient = user.patient_profile

            except Patient.DoesNotExist:
                messages.error(
                    request,
                    'This account is not registered as a patient.'
                )

                return redirect('patient_login')

            login(request, user)

            messages.success(
                request,
                f'Welcome back, {patient.first_name}!'
            )

            return redirect('patient_dashboard')

        messages.error(
            request,
            'Invalid username or password.'
        )

    return render(
        request,
        'patients/patient_login.html'
    )


# ==========================================================
# PATIENT DASHBOARD
# ==========================================================

@login_required(login_url='patient_login')
def patient_dashboard(request):

    patient = get_object_or_404(
        Patient,
        user=request.user
    )

    appointments = Appointment.objects.filter(
        patient=patient
    ).select_related(
        'doctor'
    ).order_by('-appointment_date')

    context = {
        'patient': patient,
        'appointments': appointments,
        'total_appointments': appointments.count(),
        'unread_count': Notification.objects.filter(
    recipient=request.user,
    is_read=False
).count(),
    }

    return render(
        request,
        'patients/patient_dashboard.html',
        context
    )


# ==========================================================
# PATIENT LOGOUT
# ==========================================================

@require_POST
@login_required(login_url='patient_login')
def patient_logout(request):

    logout(request)

    messages.success(
        request,
        'You have logged out successfully.'
    )

    return redirect('patient_login')


# ==========================================================
# PATIENT APPOINTMENT REQUEST
# ==========================================================
@login_required(login_url='patient_login')
def patient_appointment_request(request):

    patient = get_object_or_404(
        Patient,
        user=request.user
    )

    if request.method == 'POST':
        form = PatientAppointmentRequestForm(request.POST)

        if form.is_valid():

            appointment = form.save(commit=False)

            appointment.patient = patient
            appointment.user = request.user
            appointment.status = 'Pending'

            appointment.save()

            # =================================
            # NOTIFY ALL STAFF AND DOCTORS
            # =================================

            recipients = get_staff_and_doctor_users()

            send_appointment_notification(
                appointment=appointment,
                recipients=recipients,
                title='New Appointment Request',
                message=(
                    f'{patient.first_name} {patient.last_name} '
                    f'has requested an appointment for '
                    f'{appointment.appointment_date} at '
                    f'{appointment.appointment_time}.'
                ),
                link=reverse('appointment_list')
            )

            messages.success(
                request,
                'Your appointment request has been submitted. '
                'Please wait for the doctor to respond.'
            )

            return redirect('patient_dashboard')

    else:
        form = PatientAppointmentRequestForm()

    return render(
        request,
        'patients/patient_appointment_request.html',
        {
            'form': form
        }
    )
# ==========================================================
# DOCTOR APPOINTMENT INBOX
# ==========================================================

@login_required(login_url='login')
@role_required('Doctor')
def doctor_appointment_inbox(request):

    try:
        doctor = request.user.doctor_profile

    except Doctor.DoesNotExist:
        return HttpResponseForbidden(
            'Your account is not linked to a Doctor profile. '
            'Please contact the administrator.'
        )

    appointments = Appointment.objects.filter(
        doctor=doctor,
        status='Pending'
    ).select_related(
        'patient',
        'doctor'
    ).order_by(
        'appointment_date',
        'appointment_time'
    )

    return render(
        request,
        'patients/doctor_appointment_inbox.html',
        {
            'doctor': doctor,
            'appointments': appointments,
        }
    )


# ==========================================================
# DOCTOR APPOINTMENT DECISION
# ==========================================================

@require_POST
@login_required(login_url='login')
@role_required('Doctor')
def doctor_appointment_decision(request, pk):

    try:
        doctor = request.user.doctor_profile

    except Doctor.DoesNotExist:
        return HttpResponseForbidden(
            'Your account is not linked to a Doctor profile.'
        )

    appointment = get_object_or_404(
        Appointment,
        pk=pk,
        doctor=doctor,
        status='Pending'
    )

    decision = request.POST.get('decision')

    doctor_response = request.POST.get(
        'doctor_response', ''
    ).strip()

    if decision == 'approve':

        existing_appointment = Appointment.objects.filter(
            doctor=doctor,
            appointment_date=appointment.appointment_date,
            appointment_time=appointment.appointment_time,
            status='Approved'
        ).exclude(
            pk=appointment.pk
        ).exists()

        if existing_appointment:
            messages.error(
                request,
                'You already have an approved appointment '
                'at this date and time.'
            )

            return redirect('doctor_appointment_inbox')

        appointment.status = 'Approved'

        appointment.doctor_response = (
            doctor_response
            or 'Your appointment request has been approved.'
        )

        appointment.save()

        messages.success(
            request,
            'Appointment approved successfully.'
        )

    elif decision == 'decline':

        if not doctor_response:
            messages.error(
                request,
                'Please provide a reason for declining the request.'
            )

            return redirect('doctor_appointment_inbox')

        appointment.status = 'Declined'
        appointment.doctor_response = doctor_response
        appointment.save()

        messages.success(
            request,
            'Appointment request declined.'
        )

    else:
        messages.error(
            request,
            'Invalid appointment decision.'
        )

    return redirect('doctor_appointment_inbox')


# ==========================================================
# DOCTOR DASHBOARD
# ==========================================================

@login_required(login_url='login')
@role_required('Doctor')
def doctor_dashboard(request):

    try:
        doctor = request.user.doctor_profile

    except Doctor.DoesNotExist:
        return HttpResponseForbidden(
            'Your account is not linked to a Doctor profile. '
            'Please contact the administrator.'
        )

    pending_appointments = Appointment.objects.filter(
        doctor=doctor,
        status='Pending'
    ).count()

    approved_appointments = Appointment.objects.filter(
        doctor=doctor,
        status='Approved'
    ).count()

    recent_appointments = Appointment.objects.filter(
        doctor=doctor
    ).select_related(
        'patient'
    ).order_by(
        '-appointment_date',
        '-appointment_time'
    )[:10]

    context = {
        'doctor': doctor,
        'pending_appointments': pending_appointments,
        'approved_appointments': approved_appointments,
        'recent_appointments': recent_appointments,
    }

    return render(
        request,
        'patients/doctor_dashboard.html',
        context
    )


# ==========================================================
# ROLE REDIRECTION
# STAFF GO TO THE CENTRAL DASHBOARD
# PATIENTS GO TO THEIR PATIENT PORTAL
# ==========================================================

@login_required(login_url='login')
def role_redirect(request):

    user = request.user

    if is_administrator(user):
        return redirect('dashboard')

    # Patients use their separate portal.
    try:
        user.patient_profile
        return redirect('patient_dashboard')

    except Patient.DoesNotExist:
        pass

    # All staff, including doctors, use the central dashboard.
    user_roles = get_user_roles(user)

    staff_roles = {
        'Doctor',
        'Nurse',
        'Receptionist',
        'Pharmacist',
        'Laboratory Technician',
        'Accountant',
    }

    if user_roles.intersection(staff_roles):
        return redirect('dashboard')

    messages.error(
        request,
        'Your account is not linked to a valid staff or patient profile.'
    )

    logout(request)

    return redirect('login')

@login_required(login_url='login')
def notification_list(request):

    notifications = Notification.objects.filter(
        recipient=request.user
    )

    unread_count = notifications.filter(
        is_read=False
    ).count()

    context = {
        'notifications': notifications,
        'unread_count': unread_count,
        'user_roles': get_user_roles(request.user),
        'is_administrator': is_administrator(request.user),
    }

    return render(
        request,
        'patients/notification_list.html',
        context
    )


@login_required(login_url='login')
def notification_mark_read(request, notification_id):

    notification = get_object_or_404(
        Notification,
        id=notification_id,
        recipient=request.user
    )

    notification.is_read = True
    notification.save(update_fields=['is_read'])

    if notification.link:
        return redirect(notification.link)

    return redirect('notification_list')


def get_staff_and_doctor_users():
    """Return active users with a staff or doctor role/profile."""
    staff_roles = [
        'Admin',
        'Doctor',
        'Nurse',
        'Receptionist',
        'Pharmacist',
        'Laboratory Technician',
        'Accountant',
    ]

    return User.objects.filter(
        is_active=True
    ).filter(
        Q(groups__name__in=staff_roles)
        | Q(doctor_profile__isnull=False)
        | Q(staff_profile__isnull=False)
    ).distinct()

def send_appointment_notification(
    appointment,
    recipients,
    title,
    message,
    link
):
    notifications = []

    for recipient in recipients.distinct():
        if not recipient.is_active:
            continue

        notifications.append(
            Notification(
                recipient=recipient,
                title=title,
                message=message,
                category='Appointment',
                link=link
            )
        )

    if notifications:
        Notification.objects.bulk_create(notifications)


@login_required(login_url='patient_login')
def patient_notifications(request):
    notifications = Notification.objects.filter(
        recipient=request.user
    )

    context = {
        'notifications': notifications,
        'unread_count': notifications.filter(is_read=False).count(),
        'read_count': notifications.filter(is_read=True).count(),
    }

    return render(
        request,
        'patients/patient_notifications.html',
        context
    )


@login_required(login_url='patient_login')
@require_POST
def patient_notification_mark_read(request, notification_id):
    notification = get_object_or_404(
        Notification,
        id=notification_id,
        recipient=request.user
    )

    notification.is_read = True
    notification.save(update_fields=['is_read'])

    messages.success(request, 'Notification marked as read.')

    return redirect('patient_notifications')

@login_required(login_url='login')
@role_required('Doctor')
def prescription_create(request):

    try:
        doctor = request.user.doctor_profile
    except Doctor.DoesNotExist:
        return HttpResponseForbidden(
            'Your account is not linked to a Doctor profile.'
        )

    if request.method == 'POST':
        form = PrescriptionForm(request.POST)

        if form.is_valid():
            prescription = form.save(commit=False)
            prescription.doctor = doctor

            formset = PrescriptionItemFormSet(
                request.POST,
                instance=prescription
            )

            if formset.is_valid():
                with transaction.atomic():
                    prescription.save()
                    formset.instance = prescription
                    formset.save()

                messages.success(
                    request,
                    'Prescription created successfully.'
                )

                return redirect('prescription_create')

            messages.error(
                request,
                'Please correct the medicine details.'
            )

        else:
            formset = PrescriptionItemFormSet(request.POST)

    else:
        form = PrescriptionForm()
        formset = PrescriptionItemFormSet()

    context = {
        'form': form,
        'formset': formset,
    }

    return render(
        request,
        'patients/prescription_form.html',
        context
    )

@login_required(login_url='login')
@role_required('Doctor', 'Pharmacist', 'Admin')
def prescription_list(request):

    prescriptions = Prescription.objects.select_related(
        'patient',
        'doctor'
    ).prefetch_related(
        'items__medicine'
    ).order_by('-created_at')

    return render(
        request,
        'patients/prescription_list.html',
        {'prescriptions': prescriptions}
    )


@login_required(login_url='patient_login')
def patient_prescriptions(request):

    patient = get_object_or_404(
        Patient,
        user=request.user
    )

    prescriptions = Prescription.objects.filter(
        patient=patient
    ).select_related(
        'doctor'
    ).prefetch_related(
        'items__medicine'
    ).order_by('-created_at')

    return render(
        request,
        'patients/patient_prescriptions.html',
        {
            'patient': patient,
            'prescriptions': prescriptions
        }
    )
