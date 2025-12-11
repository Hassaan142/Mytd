# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.contrib.auth import get_user_model
from django.contrib.auth import forms as auth_forms

# from suit.widgets import SuitSplitDateTimeWidget


from accounts.models import User


class UserCreationForm(auth_forms.UserCreationForm):
    """
    A form that creates a user, with no privileges, from the given email and
    password.
    """

    class Meta:
        model = get_user_model()
        fields = ("email",)


class UserChangeForm(auth_forms.UserChangeForm):

    class Meta:
        model = get_user_model()
        fields = '__all__'
        # widgets = {
        #     'last_login': SuitSplitDateTimeWidget,
        #     'date_created': SuitSplitDateTimeWidget,
        # }
