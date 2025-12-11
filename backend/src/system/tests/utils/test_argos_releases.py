# -*- coding: utf-8 -*-
import os
from operator import itemgetter

from unittest import mock
from django.test import TestCase, override_settings
from system.models import ArgosRelease
from system.utils.argos_releases import (
    StorageArgosReleasesFetcher,
    read_and_store_argos_versions,
)


class ArgosReleasesTest(TestCase):
    @override_settings(
        SYSTEM_DATA_ROOT=os.path.dirname(__file__),
        ARGOS_RELEASES_STORAGE="system.utils.argos_releases.ArgosReleasesLocalStorage",
    )
    def test_read_releases(self):
        fetcher = StorageArgosReleasesFetcher()
        releases = fetcher.get_releases()

        releases.sort(key=itemgetter("version"))
        self.assertEqual(len(releases), 2)
        self.assertEqual(releases[0]["version"], "v0.0.151")
        self.assertEqual(releases[0]["deps"]["jetpack"]["version"], "4.4")
        self.assertEqual(
            releases[0]["deps"]["camera_driver"]["version"],
            "e-CAM21_CUNX_PHOTON_L4T32.6.1_24-FEB-2022_R02",
        )
        self.assertEqual(
            releases[0]["deps"]["camera_driver"]["md5sum"],
            "e2142dda3bba8bfed894cdfad124b513",
        )

        self.assertEqual(releases[1]["version"], "v0.0.152")
        self.assertEqual(releases[1]["deps"]["jetpack"]["version"], "4.6")
        self.assertEqual(
            releases[1]["deps"]["camera_driver"]["version"],
            "e-CAM21_CUNX_PHOTON_L4T32.6.1_24-FEB-2022_R02",
        )
        self.assertEqual(
            releases[1]["deps"]["camera_driver"]["md5sum"],
            "e2142dda3bba8bfed894cdfad124b513",
        )

    def test_read_and_store_argos_versions(self):
        fetcher_mock = mock.MagicMock(spec=StorageArgosReleasesFetcher)
        fetcher_mock.get_releases.return_value = [
            {
                "version": "v0.0.140",
                "deps": {
                    "jetpack": {"version": "4.4", "md5sum": ""},
                    "camera_driver": {
                        "version": "e-CAM21_CUNX_PHOTON_L4T32.6.1_24-FEB-2022_R02",
                        "md5sum": "e2142dda3bba8bfed894cdfad124b513",
                    },
                },
            },
            {
                "version": "v0.0.141",
                "deps": {
                    "jetpack": {"version": "4.6", "md5sum": ""},
                    "camera_driver": {
                        "version": "e-CAM21_CUNX_PHOTON_L4T32.6.1_24-FEB-2022_R02",
                        "md5sum": "e2142dda3bba8bfed894cdfad124b513",
                    },
                },
            },
        ]

        with mock.patch(
            "system.utils.argos_releases.StorageArgosReleasesFetcher",
            return_value=fetcher_mock,
        ):
            read_and_store_argos_versions()

        self.assertEqual(fetcher_mock.get_releases.call_count, 1)
        self.assertTrue(
            ArgosRelease.objects.filter(
                version="v0.0.140",
            ).exists()
        )
        self.assertTrue(
            ArgosRelease.objects.filter(
                version="v0.0.141",
            ).exists()
        )
