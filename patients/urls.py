
from django.urls import path
from . import views


urlpatterns = [

    # ==========================================
    # MAIN DASHBOARD
    # ==========================================
   # ==========================================
# PUBLIC HOMEPAGE AND STAFF DASHBOARD
# ==========================================
path('', views.public_home, name='public_home'),
path('dashboard/', views.dashboard, name='dashboard'),

    # ==========================================
    # PATIENT MANAGEMENT
    # ==========================================
    path('patients/', views.patient_list, name='patient_list'),
    path('patients/add/', views.patient_create, name='patient_create'),
    path('patients/<int:pk>/edit/', views.patient_edit, name='patient_edit'),
    path('patients/<int:pk>/delete/', views.patient_delete, name='patient_delete'),

    # ==========================================
    # DOCTOR MANAGEMENT
    # ==========================================
    path('doctors/', views.doctor_list, name='doctor_list'),
    path('doctors/add/', views.doctor_create, name='doctor_create'),
    path('doctors/<int:pk>/edit/', views.doctor_edit, name='doctor_edit'),
    path('doctors/<int:pk>/delete/', views.doctor_delete, name='doctor_delete'),

    # ==========================================
    # APPOINTMENT MANAGEMENT
    # ==========================================
    path('appointments/', views.appointment_list, name='appointment_list'),
    path('appointments/add/', views.appointment_create, name='appointment_create'),
    path(
        'appointments/<int:pk>/update-status/',
        views.appointment_update_status,
        name='appointment_update_status'
    ),
    path('appointments/<int:pk>/edit/', views.appointment_edit, name='appointment_edit'),
    path('appointments/<int:pk>/delete/', views.appointment_delete, name='appointment_delete'),

    # ==========================================
    # MEDICAL RECORDS
    # ==========================================
    path('medical-records/', views.medical_record_list, name='medical_record_list'),
    path('medical-records/add/', views.medical_record_create, name='medical_record_create'),
    path('medical-records/<int:pk>/edit/', views.medical_record_edit, name='medical_record_edit'),
    path('medical-records/<int:pk>/delete/', views.medical_record_delete, name='medical_record_delete'),

    # ==========================================
    # BILLING MANAGEMENT
    # ==========================================
    path('billing/', views.bill_list, name='bill_list'),
    path('billing/add/', views.bill_create, name='bill_create'),
    path('billing/<int:pk>/edit/', views.bill_edit, name='bill_edit'),
    path('billing/<int:pk>/delete/', views.bill_delete, name='bill_delete'),
    path('billing/dashboard/', views.billing_dashboard, name='billing_dashboard'),

    # ==========================================
    # PHARMACY MANAGEMENT
    # ==========================================
    path('pharmacy/', views.medicine_list, name='medicine_list'),
    path('pharmacy/add/', views.medicine_create, name='medicine_create'),
    path('pharmacy/<int:pk>/edit/', views.medicine_edit, name='medicine_edit'),
    path('pharmacy/<int:pk>/delete/', views.medicine_delete, name='medicine_delete'),

    # ==========================================
    # LABORATORY MANAGEMENT
    # ==========================================
    path('laboratory/', views.lab_test_list, name='lab_test_list'),
    path('laboratory/add/', views.lab_test_create, name='lab_test_create'),
    path('laboratory/<int:pk>/edit/', views.lab_test_edit, name='lab_test_edit'),
    path('laboratory/<int:pk>/delete/', views.lab_test_delete, name='lab_test_delete'),

    # ==========================================
    # STAFF MANAGEMENT
    # ==========================================
    path('staff/', views.staff_list, name='staff_list'),
    path('staff/add/', views.staff_create, name='staff_create'),
    path('staff/<int:pk>/edit/', views.staff_edit, name='staff_edit'),
    path('staff/<int:pk>/delete/', views.staff_delete, name='staff_delete'),

    # ==========================================
    # NURSE MANAGEMENT
    # ==========================================
    path('nurses/', views.nurse_list, name='nurse_list'),
    path('nurses/<int:pk>/', views.nurse_detail, name='nurse_detail'),
    path('nurses/<int:pk>/edit/', views.nurse_edit, name='nurse_edit'),

    # ==========================================
    # AUTHENTICATION
    # ==========================================
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('register/', views.register_view, name='register'),

    # ==========================================
    # STAFF REGISTRATION
    # ==========================================
    path(
        'staff-registration/',
        views.staff_registration_view,
        name='staff_registration'
    ),
    path(
        'staff/password-setup/<str:uid>/<str:token>/',
        views.staff_password_setup_view,
        name='staff_password_setup'
    ),

    # ==========================================
    # PAYSTACK PAYMENT INTEGRATION
    # ==========================================
    path(
        'bills/<int:bill_id>/pay/',
        views.initialize_paystack_payment,
        name='initialize_paystack_payment'
    ),
    path('paystack/callback/', views.paystack_callback, name='paystack_callback'),
    path('paystack/webhook/', views.paystack_webhook, name='paystack_webhook'),
    path('paystack/status/', views.paystack_status, name='paystack_status'),

    # ==========================================
    # PAYMENT HISTORY
    # ==========================================
    path('payments/history/', views.payment_history, name='payment_history'),
    path('payments/export/', views.export_payment_history, name='export_payment_history'),

    # ==========================================
    # PUBLIC WEBSITE
    # ==========================================
    path('welcome/', views.public_home, name='public_home'),
    path('welcome/doctors/', views.public_doctors, name='public_doctors'),
    path('welcome/register/', views.patient_public_register, name='patient_public_register'),
    path('welcome/login/', views.patient_login, name='patient_login'),
    path('welcome/patient-dashboard/', views.patient_dashboard, name='patient_dashboard'),
    path('welcome/logout/', views.patient_logout, name='patient_logout'),
    path(
        'welcome/appointment-request/',
        views.patient_appointment_request,
        name='patient_appointment_request'
    ),

    # ==========================================
    # DOCTOR PORTAL
    # ==========================================
    path('doctor/dashboard/', views.doctor_dashboard, name='doctor_dashboard'),
    path(
        'doctor/appointment-inbox/',
        views.doctor_appointment_inbox,
        name='doctor_appointment_inbox'
    ),
    path(
        'doctor/appointment/<int:pk>/decision/',
        views.doctor_appointment_decision,
        name='doctor_appointment_decision'
    ),

    # ==========================================
    # ROLE-BASED REDIRECTION
    # ==========================================
    path('account/redirect/', views.role_redirect, name='role_redirect'),
path(
    'notifications/',
    views.notification_list,
    name='notification_list'
),

path(
    'notifications/<int:notification_id>/read/',
    views.notification_mark_read,
    name='notification_mark_read'
),
path(
    'patient/notifications/',
    views.patient_notifications,
    name='patient_notifications'
),

path(
    'patient/notifications/<int:notification_id>/read/',
    views.patient_notification_mark_read,
    name='patient_notification_mark_read'
),
path(
    'patient/medical-records/',
    views.patient_medical_records,
    name='patient_medical_records'
),
path(
    'prescriptions/create/',
    views.prescription_create,
    name='prescription_create'
),
path(
    'prescriptions/',
    views.prescription_list,
    name='prescription_list'
),

path(
    'patient/prescriptions/',
    views.patient_prescriptions,
    name='patient_prescriptions'
),
]
