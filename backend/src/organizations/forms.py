# -*- coding: utf-8 -*-
"""
"""

from __future__ import annotations

from django.forms import ModelForm, ModelChoiceField

from organizations.models import Customer, Distributor


class CustomerForm(ModelForm):
    class Meta:
        model = Customer
        fields = [
            'master_data_id', 'parent_distributor', 'name', 'unit', 'coordinates', 'timezone', 'homepage', 'logo',
            'address_street', 'address_postal_code', 'address_city', 'address_region', 'address_country_code',
        ]


class DistributorForm(ModelForm):
    class Meta:
        model = Distributor
        fields = [
            'master_data_id', 'name', 'unit', 'coordinates', 'timezone', 'homepage', 'logo',
            'address_street', 'address_postal_code', 'address_city', 'address_region', 'address_country_code',
        ]
