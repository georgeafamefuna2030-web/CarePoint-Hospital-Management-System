
from django import forms
from .models import Appointment, Doctor


class PatientAppointmentRequestForm(forms.ModelForm):

    class Meta:
        model = Appointment

        fields = [
            'doctor',
            'appointment_date',
            'appointment_time',
            'reason',
        ]

        widgets = {
            'doctor': forms.Select(
                attrs={
                    'class': 'form-control'
                }
            ),

            'appointment_date': forms.DateInput(
                attrs={
                    'class': 'form-control',
                    'type': 'date'
                }
            ),

            'appointment_time': forms.TimeInput(
                attrs={
                    'class': 'form-control',
                    'type': 'time'
                }
            ),

            'reason': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 4,
                    'placeholder': 'Explain the reason for your appointment'
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['doctor'].queryset = Doctor.objects.all()

        self.fields['doctor'].empty_label = 'Select a doctor'
