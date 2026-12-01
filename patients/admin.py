from django.contrib import admin

# Register your models here.
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.contrib import admin
from .models import Patient


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'first_name',
        'last_name',
        'gender',
        'phone',
        'created_at',
    )

    search_fields = (
        'first_name',
        'last_name',
        'phone',
        'email',
    )

    list_filter = ('gender', 'created_at')



from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from django.utils import timezone

from .models import StaffRegistrationRequest, Doctor


User = get_user_model()


@admin.register(StaffRegistrationRequest)
class StaffRegistrationRequestAdmin(admin.ModelAdmin):
    list_display = (
        'username',
        'first_name',
        'last_name',
        'requested_role',
        'status',
        'created_at',
    )

    list_filter = ('status', 'requested_role')
    search_fields = (
        'username',
        'first_name',
        'last_name',
        'email',
    )

    readonly_fields = ('created_at', 'reviewed_at')

    actions = ['approve_applications', 'reject_applications']

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_change_permission(
            request, obj
        )

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_delete_permission(
            request, obj
        )

    def has_add_permission(self, request):
        return request.user.is_superuser and super().has_add_permission(
            request
        )

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser and super().has_view_permission(
            request, obj
        )

   
    @admin.action(description='Approve selected staff applications')
    def approve_applications(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(
                request,
                'Only a superuser can approve staff applications.',
                level=messages.ERROR,
            )
            return

        approved = 0

        for application_id in queryset.values_list('pk', flat=True):
            try:
                with transaction.atomic():
                    application = (
                        StaffRegistrationRequest.objects
                        .select_for_update()
                        .get(pk=application_id)
                    )

                    if application.status != 'Pending':
                        continue

                    if User.objects.filter(
                        username__iexact=application.username
                    ).exists():
                        raise ValueError(
                            f'{application.username}: username already exists.'
                        )

                    if application.email and User.objects.filter(
                        email__iexact=application.email
                    ).exists():
                        raise ValueError(
                            f'{application.username}: email already exists.'
                        )

                    if not application.email:
                        raise ValueError(
                            f'{application.username}: an email address is required.'
                        )

                    role = application.requested_role

                    group = Group.objects.filter(name=role).first()
                    if group is None:
                        raise ValueError(
                            f'The Django group "{role}" does not exist.'
                        )

                    if role == 'Doctor':
                        valid_specializations = dict(
                            Doctor.SPECIALIZATION_CHOICES
                        )

                        if application.specialization not in valid_specializations:
                            raise ValueError(
                                f'{application.username}: select a valid '
                                'doctor specialization before approval.'
                            )

                        if Doctor.objects.filter(
                            email__iexact=application.email
                        ).exists():
                            raise ValueError(
                                f'{application.username}: a doctor record '
                                'already uses this email.'
                            )

                    user = User.objects.create_user(
                        username=application.username,
                        email=application.email,
                        first_name=application.first_name,
                        last_name=application.last_name,
                        password=None,
                    )

                    user.set_unusable_password()
                    user.save()
                    user.groups.add(group)

                    if role == 'Doctor':
                        Doctor.objects.create(
                            first_name=application.first_name,
                            last_name=application.last_name,
                            specialization=application.specialization,
                            phone=application.phone,
                            email=application.email,
                            address=application.address,
                        )

                    application.status = 'Approved'
                    application.reviewed_at = timezone.now()
                    application.invitation_sent_at = timezone.now()
                    application.save(
                        update_fields=[
                            'status',
                            'reviewed_at',
                            'invitation_sent_at',
                        ]
                    )

                # Send the invitation after the database transaction commits.
                uid = urlsafe_base64_encode(force_bytes(user.pk))
                token = default_token_generator.make_token(user)

                setup_path = reverse(
                    'staff_password_setup',
                    kwargs={'uid': uid, 'token': token},
                )
                setup_url = request.build_absolute_uri(setup_path)

                send_mail(
                    subject='CarePoint staff account: Set your password',
                    message=(
                        f'Hello {application.first_name},\n\n'
                        'Your CarePoint staff application has been approved.\n'
                        'Use the link below to create your password:\n\n'
                        f'{setup_url}\n\n'
                        'This invitation expires after 24 hours and can be '
                        'used only once. If you did not request this account, '
                        'contact the CarePoint administrator.'
                    ),
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[application.email],
                    fail_silently=False,
                )

                approved += 1

            except (ValueError, Group.DoesNotExist) as error:
                self.message_user(
                    request,
                    str(error),
                    level=messages.ERROR,
                )

        if approved:
            self.message_user(
                request,
                f'{approved} application(s) approved and invitation email(s) '
                'generated. Check the development server terminal.',
                level=messages.SUCCESS,
            )

    @admin.action(description='Reject selected staff applications')
    def reject_applications(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(
                request,
                'Only a superuser can reject staff applications.',
                level=messages.ERROR,
            )
            return

        updated = queryset.filter(status='Pending').update(
            status='Rejected',
            reviewed_at=timezone.now(),
        )

        self.message_user(
            request,
            f'{updated} pending application(s) rejected.',
            level=messages.SUCCESS,
        )

from .models import Payment

admin.site.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = (
        'reference',
        'bill',
        'amount',
        'payment_method',
        'status',
        'created_at',
        'paid_at',
    )

    list_filter = (
        'status',
        'payment_method',
        'created_at',
    )

    search_fields = (
        'reference',
        'bill__patient__first_name',
        'bill__patient__last_name',
    )

    readonly_fields = (
        'reference',
        'created_at',
        'paid_at',
    )