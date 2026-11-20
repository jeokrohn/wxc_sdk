from __future__ import annotations

import builtins
from collections.abc import Generator
from datetime import datetime
from json import loads
from os import PathLike
from typing import BinaryIO, Optional, Union, Any

from dateutil.parser import isoparse
from pydantic import Field, TypeAdapter
from requests_toolbelt import MultipartEncoder

from wxc_sdk.api_child import ApiChild
from wxc_sdk.base import ApiModel, _multipart_upload, dt_iso_str, enum_str
from wxc_sdk.base import SafeEnum as Enum


__all__ = ['CallingServiceSettingsApi', 'GetCallCaptionsObject', 'GetVoicemailRulesObject',
           'GetVoicemailRulesObjectBlockPreviousPasscodes', 'GetVoicemailRulesObjectDefaultVoicemailPinRules',
           'GetVoicemailRulesObjectDefaultVoicemailPinRulesBlockContiguousSequences',
           'GetVoicemailRulesObjectDefaultVoicemailPinRulesBlockRepeatedDigits',
           'GetVoicemailRulesObjectDefaultVoicemailPinRulesLength', 'GetVoicemailRulesObjectExpirePasscode',
           'GetVoicemailSettingsObject', 'Language', 'OrganizationStatusGetObject']


class GetVoicemailRulesObjectDefaultVoicemailPinRulesBlockRepeatedDigits(ApiModel):
    #: If enabled, checks for sequence of the same digit being repeated.
    enabled: Optional[bool] = None
    #: Maximum number of repeated digit sequence allowed. The minimum value is 1. The maximum value is 6.
    max_: Optional[int] = None


class GetVoicemailRulesObjectDefaultVoicemailPinRulesBlockContiguousSequences(ApiModel):
    #: If enabled, passcode should not contain a numerical sequence.
    enabled: Optional[bool] = None
    #: Specifies the maximum length of an ascending numerical sequence allowed. The minimum value is 2. The maximum
    #: value is 5. Example: If this value is set to 3, then 123856 is allowed, but 123485 is not allowed (since the
    #: ascending sequence 1234 exceeds 3 digits).
    number_of_ascending_digits: Optional[int] = None
    #: Specifies the maximum length of a descending numerical sequence allowed. The minimum value is 2. The maximum
    #: value is 5. Example: If this value is set to 3, then 321856 is allowed, but 432185 is not allowed (since the
    #: descending sequence 4321 exceeds 3 digits).
    number_of_descending_digits: Optional[int] = None


class GetVoicemailRulesObjectDefaultVoicemailPinRulesLength(ApiModel):
    #: The minimum value is 2. The maximum value is 15.
    min: Optional[int] = None
    #: The minimum value is 3. The maximum value is 30.
    max_: Optional[int] = None


class GetVoicemailRulesObjectDefaultVoicemailPinRules(ApiModel):
    #: If enabled, the passcode cannot contain repeated patterns. For example, 121212 and 123123.
    block_repeated_patterns_enabled: Optional[bool] = None
    #: Settings to prevent single digits from being repeated in the passcode. For example, with a maximum value of 3,
    #: 111222 is allowed but 112222 is not allowed since it contains a repeated digit sequence longer than 3.
    block_repeated_digits: Optional[GetVoicemailRulesObjectDefaultVoicemailPinRulesBlockRepeatedDigits] = None
    #: Settings for not allowing numerical sequence in passcode (for example, 012345 or 987654).
    block_contiguous_sequences: Optional[GetVoicemailRulesObjectDefaultVoicemailPinRulesBlockContiguousSequences] = None
    #: Length of the passcode.
    length: Optional[GetVoicemailRulesObjectDefaultVoicemailPinRulesLength] = None
    #: If enabled, the default voicemail passcode can be set.
    default_voicemail_pin_enabled: Optional[bool] = None


class GetVoicemailRulesObjectExpirePasscode(ApiModel):
    #: If enabled, passcode expires after the number of days specified.
    enabled: Optional[bool] = None
    #: Number of days for password expiry. The minimum value is 15. The maximum value is 180.
    number_of_days: Optional[int] = None


class GetVoicemailRulesObjectBlockPreviousPasscodes(ApiModel):
    #: If enabled, set how many of the previous passcodes are not allowed to be re-used.
    enabled: Optional[bool] = None
    #: Number of previous passcodes. The minimum value is 1. The maximum value is 10.
    number_of_passcodes: Optional[int] = None


class GetVoicemailRulesObject(ApiModel):
    #: Default voicemail passcode requirements.
    default_voicemail_pin_rules: Optional[GetVoicemailRulesObjectDefaultVoicemailPinRules] = None
    #: Settings for passcode expiry.
    expire_passcode: Optional[GetVoicemailRulesObjectExpirePasscode] = None
    #: Settings for passcode changes.
    change_passcode: Optional[GetVoicemailRulesObjectExpirePasscode] = None
    #: Settings for previous passcode usage.
    block_previous_passcodes: Optional[GetVoicemailRulesObjectBlockPreviousPasscodes] = None


class GetVoicemailSettingsObject(ApiModel):
    #: When enabled, you can set the deletion conditions for expired messages.
    message_expiry_enabled: Optional[bool] = None
    #: Number of days after which messages expire.
    number_of_days_for_message_expiry: Optional[int] = None
    #: When enabled, all read and unread voicemail messages will be deleted based on the time frame you set. When
    #: disabled, all unread voicemail messages will be kept.
    strict_deletion_enabled: Optional[bool] = None
    #: When enabled, people in the organization can configure the email forwarding of voicemails.
    voice_message_forwarding_enabled: Optional[bool] = None
    #: This field allows the callers to access the voice portal by pressing the * key during the voicemail deposit or
    #: after sending a message.
    voice_portal_access_vmdeposit_enabled: Optional[bool] = Field(alias='voicePortalAccessVMDepositEnabled', default=None)


class Language(ApiModel):
    #: Language name.
    name: Optional[str] = None
    #: Language code.
    code: Optional[str] = None


class GetCallCaptionsObject(ApiModel):
    #: Organization-level closed captions are enabled or disabled.
    org_closed_captions_enabled: Optional[bool] = None
    #: Organization-level transcripts are enabled or disabled.
    org_transcripts_enabled: Optional[bool] = None


class OrganizationStatusGetObject(ApiModel):
    #: `true` if the organization is categorized as large organization.
    is_large_org: Optional[bool] = None
    #: The threshold percentage represents the percentage of the threshold reached to categorize an organization as a
    #: large organization.
    large_org_threshold_percentage: Optional[int] = None


class CallingServiceSettingsApi(ApiChild, base='telephony/config'):
    """
    Calling Service Settings
    
    Calling Service Settings supports reading and writing of Webex Calling service settings for a specific
    organization.
    
    Viewing these read-only organization settings requires a full or read-only administrator auth token with a scope of
    `spark-admin:telephony_config_read`.
    
    Modifying these organization settings requires a full administrator auth token with a scope of
    `spark-admin:telephony_config_write`.
    
    A partner administrator can retrieve or change settings in a customer's organization using the optional `orgId`
    query parameter.
    """

    def read_the_list_of_announcement_languages(self, tts_language: bool = None) -> builtins.list[Language]:
        """
        Read the List of Announcement Languages

        List all languages supported by Webex Calling for announcements and voice prompts.

        Retrieving announcement languages requires a full or read-only administrator or location administrator auth
        token with a scope of `spark-admin:telephony_config_read`.

        :param tts_language: Filter languages by TTS support.
        :type tts_language: bool
        :rtype: list[Language]
        """
        params: dict[str, Any] = dict()
        if tts_language is not None:
            params['ttsLanguage'] = str(tts_language).lower()
        url = self.ep('announcementLanguages')
        data = super().get(url, params=params)
        r = TypeAdapter(list[Language]).validate_python(data['languages'])
        return r

    def get_the_organization_call_captions_settings(self, org_id: str = None) -> GetCallCaptionsObject:
        """
        Get the organization call captions settings

        Retrieve the organization's call captions settings.

        The call caption feature allows the customer to enable and manage closed captions and transcript functionality
        (rolling caption panel) in Webex Calling, without requiring the user to escalate the call to a meeting.

        This API requires a full or read-only administrator auth token with a scope of
        `spark-admin:telephony_config_read`.

        :param org_id: Unique identifier for the organization.
        :type org_id: str
        :rtype: :class:`GetCallCaptionsObject`
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        url = self.ep('callCaptions')
        data = super().get(url, params=params)
        r = GetCallCaptionsObject.model_validate(data)
        return r

    def update_the_organization_call_captions_settings(self, org_closed_captions_enabled: bool = None,
                                                       org_transcripts_enabled: bool = None,
                                                       org_id: str = None) -> None:
        """
        Update the organization call captions settings

        Update the organization's call captions settings.

        The call caption feature allows the customer to enable and manage closed captions and transcript functionality
        (rolling caption panel) in Webex Calling, without requiring the user to escalate the call to a meeting.

        This API requires a full administrator auth token with a scope of `spark-admin:telephony_config_write`.

        :param org_closed_captions_enabled: Enable or disable organization-level closed captions.
        :type org_closed_captions_enabled: bool
        :param org_transcripts_enabled: Enable or disable organization-level transcripts.
        :type org_transcripts_enabled: bool
        :param org_id: Unique identifier for the organization.
        :type org_id: str
        :rtype: None
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        body: dict[str, Any] = dict()
        if org_closed_captions_enabled is not None:
            body['orgClosedCaptionsEnabled'] = org_closed_captions_enabled
        if org_transcripts_enabled is not None:
            body['orgTranscriptsEnabled'] = org_transcripts_enabled
        url = self.ep('callCaptions')
        super().put(url, params=params, json=body)

    def get_large_organization_status(self, org_id: str = None) -> OrganizationStatusGetObject:
        """
        Get Large Organization Status

        Get the large organization status for a customer.

        Large organization status indicates whether an organization is categorized as a large organization based on the
        threshold percentage.

        This API requires a full or read-only administrator auth token with the `spark-admin:telephony_config_read`
        scope.

        :param org_id: Retrieves large organization status for this organization.
        :type org_id: str
        :rtype: :class:`OrganizationStatusGetObject`
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        url = self.ep('largeOrgStatus')
        data = super().get(url, params=params)
        r = OrganizationStatusGetObject.model_validate(data)
        return r

    def get_the_organization_music_on_hold_configuration(self, org_id: str = None) -> str:
        """
        Get the organization Music on Hold configuration

        Retrieve the organization's Music on Hold settings.

        :param org_id: Retrieve Music on Hold settings for this organization.
        :type org_id: str
        :rtype: str
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        url = self.ep('moh/settings')
        data = super().get(url, params=params)
        r = data['defaultOrgMoh']
        return r

    def update_the_organization_music_on_hold_configuration(self, default_org_moh: str = None,
                                                            org_id: str = None) -> None:
        """
        Update the organization Music on Hold configuration

        Update the organization's Music on Hold settings.

        :param default_org_moh: Default org level Music on Hold option, can be one of two options: Choose between Opus
            Number 1 (Music On Hold used in other Cisco products like UCM) and existing legacy Music On Hold.
        :type default_org_moh: str
        :param org_id: Patch Music on Hold for this organization.
        :type org_id: str
        :rtype: None
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        body: dict[str, Any] = dict()
        if default_org_moh is not None:
            body['defaultOrgMoh'] = default_org_moh
        url = self.ep('moh/settings')
        super().put(url, params=params, json=body)

    def get_voicemail_rules(self, org_id: str = None) -> GetVoicemailRulesObject:
        """
        Get Voicemail Rules

        Retrieve the organization's voicemail rules.

        Organizational voicemail rules specify the default passcode requirements. They are provided for informational
        purposes only and cannot be modified.

        Retrieving the organization's voicemail rules requires a full, user or read-only administrator or location
        administrator auth token with a scope of `spark-admin:telephony_config_read`.

        :param org_id: Retrieve voicemail rules for this organization.
        :type org_id: str
        :rtype: :class:`GetVoicemailRulesObject`
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        url = self.ep('voicemail/rules')
        data = super().get(url, params=params)
        r = GetVoicemailRulesObject.model_validate(data)
        return r

    def update_voicemail_rules(self, default_voicemail_pin_enabled: bool = None, default_voicemail_pin: str = None,
                               expire_passcode: GetVoicemailRulesObjectExpirePasscode = None,
                               change_passcode: GetVoicemailRulesObjectExpirePasscode = None,
                               block_previous_passcodes: GetVoicemailRulesObjectBlockPreviousPasscodes = None,
                               org_id: str = None) -> None:
        """
        Update Voicemail Rules

        Update the organization's default voicemail passcode and/or rules.

        Organizational voicemail rules specify the default passcode requirements.

        If you choose to set a default passcode for new people added to your organization, communicate to your people
        what that passcode is, and that it must be reset before they can access their voicemail. If this feature is
        not turned on, each new person must initially set their own passcode.

        Updating an organization's voicemail passcode and/or rules requires a full administrator auth token with a
        scope of `spark-admin:telephony_config_write`.

        :param default_voicemail_pin_enabled: Set to `true` to enable the default voicemail passcode.
        :type default_voicemail_pin_enabled: bool
        :param default_voicemail_pin: Default voicemail passcode.
        :type default_voicemail_pin: str
        :param expire_passcode: Settings for passcode expiry.
        :type expire_passcode: GetVoicemailRulesObjectExpirePasscode
        :param change_passcode: Settings for passcode changes.
        :type change_passcode: GetVoicemailRulesObjectExpirePasscode
        :param block_previous_passcodes: Settings for previous passcode usage.
        :type block_previous_passcodes: GetVoicemailRulesObjectBlockPreviousPasscodes
        :param org_id: Update voicemail rules for this organization.
        :type org_id: str
        :rtype: None
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        body: dict[str, Any] = dict()
        if default_voicemail_pin_enabled is not None:
            body['defaultVoicemailPinEnabled'] = default_voicemail_pin_enabled
        if default_voicemail_pin is not None:
            body['defaultVoicemailPin'] = default_voicemail_pin
        if expire_passcode is not None:
            body['expirePasscode'] = expire_passcode.model_dump(mode='json', by_alias=True, exclude_none=True)
        if change_passcode is not None:
            body['changePasscode'] = change_passcode.model_dump(mode='json', by_alias=True, exclude_none=True)
        if block_previous_passcodes is not None:
            body['blockPreviousPasscodes'] = block_previous_passcodes.model_dump(mode='json', by_alias=True, exclude_none=True)
        url = self.ep('voicemail/rules')
        super().put(url, params=params, json=body)

    def get_voicemail_settings(self, org_id: str = None) -> GetVoicemailSettingsObject:
        """
        Get Voicemail Settings

        Retrieve the organization's voicemail settings.

        Organizational voicemail settings determines what voicemail features a person can configure and automatic
        message expiration.

        Retrieving organization's voicemail settings requires a full, user or read-only administrator or location
        administrator auth token with a scope of `spark-admin:telephony_config_read`.

        :param org_id: Retrieve voicemail settings for this organization.
        :type org_id: str
        :rtype: :class:`GetVoicemailSettingsObject`
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        url = self.ep('voicemail/settings')
        data = super().get(url, params=params)
        r = GetVoicemailSettingsObject.model_validate(data)
        return r

    def update_voicemail_settings(self, message_expiry_enabled: bool, number_of_days_for_message_expiry: int,
                                  strict_deletion_enabled: bool = None, voice_message_forwarding_enabled: bool = None,
                                  voice_portal_access_vmdeposit_enabled: bool = None, org_id: str = None) -> None:
        """
        Update Voicemail Settings

        Update the organization's voicemail settings.

        Organizational voicemail settings determines what voicemail features a person can configure and automatic
        message expiration.

        Updating an organization's voicemail settings requires a full administrator auth token with a scope of
        `spark-admin:telephony_config_write`.

        :param message_expiry_enabled: Set to `true` to enable voicemail deletion and set the deletion conditions for
            expired messages.
        :type message_expiry_enabled: bool
        :param number_of_days_for_message_expiry: Number of days after which messages expire.
        :type number_of_days_for_message_expiry: int
        :param strict_deletion_enabled: Set to `true` to delete all read and unread voicemail messages based on the
            time frame you set. Set to `false` to keep all the unread voicemail messages.
        :type strict_deletion_enabled: bool
        :param voice_message_forwarding_enabled: Set to `true` to allow people to configure the email forwarding of
            voicemails.
        :type voice_message_forwarding_enabled: bool
        :param voice_portal_access_vmdeposit_enabled: This field allows the callers to access the voice portal by
            pressing the * key during the voicemail deposit or after sending a message.
        :type voice_portal_access_vmdeposit_enabled: bool
        :param org_id: Update voicemail settings for this organization.
        :type org_id: str
        :rtype: None
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        body: dict[str, Any] = dict()
        body['messageExpiryEnabled'] = message_expiry_enabled
        body['numberOfDaysForMessageExpiry'] = number_of_days_for_message_expiry
        if strict_deletion_enabled is not None:
            body['strictDeletionEnabled'] = strict_deletion_enabled
        if voice_message_forwarding_enabled is not None:
            body['voiceMessageForwardingEnabled'] = voice_message_forwarding_enabled
        if voice_portal_access_vmdeposit_enabled is not None:
            body['voicePortalAccessVMDepositEnabled'] = voice_portal_access_vmdeposit_enabled
        url = self.ep('voicemail/settings')
        super().put(url, params=params, json=body)
