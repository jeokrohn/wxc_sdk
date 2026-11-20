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


__all__ = ['Floor', 'Location', 'LocationAddress', 'LocationsApi']


class LocationAddress(ApiModel):
    #: Address 1
    address1: Optional[str] = None
    #: Address 2
    address2: Optional[str] = None
    #: City
    city: Optional[str] = None
    #: State code
    state: Optional[str] = None
    #: ZIP/Postal Code
    postal_code: Optional[str] = None
    #: ISO-3166 2-Letter Country Code.
    country: Optional[str] = None


class Location(ApiModel):
    #: A unique identifier for the location.
    id: Optional[str] = None
    #: The name of the location.
    name: Optional[str] = None
    #: The ID of the organization to which this location belongs.
    org_id: Optional[str] = None
    #: Time zone associated with this location.
    time_zone: Optional[str] = None
    #: The address of the location.
    address: Optional[LocationAddress] = None
    #: Latitude
    latitude: Optional[str] = None
    #: Longitude
    longitude: Optional[str] = None
    #: Notes
    notes: Optional[str] = None


class Floor(ApiModel):
    #: Unique identifier for the floor.
    id: Optional[str] = None
    #: Unique identifier for the location.
    location_id: Optional[str] = None
    #: The floor number.
    floor_number: Optional[int] = None
    #: The floor display name.
    display_name: Optional[str] = None


class LocationsApi(ApiChild, base='locations'):
    """
    Locations
    
    Locations allow you to organize users and workspaces based on a physical location. You can configure both calling
    and workspace management functions into the same location. To enable a location for Webex Calling, use the
    `Enable a Location for Webex Calling
    <https://developer.webex.com/docs/api/v1/location-call-settings/enable-a-location-for-webex-calling>`_ API.
    You can also create and inspect locations in Webex Control Hub. See `Locations on Control Hub
    <https://help.webex.com/en-us/article/ajh6iy/Locations-in-Control-Hub>`_ for more information.
    """

    def list_locations(self, name: str = None, id: str = None, org_id: str = None,
                       **params: Any) -> Generator[Location, None, None]:
        """
        List Locations

        List locations for an organization.

        * Use query parameters to filter the result set by location name, ID, or organization.

        * Long result sets will be split into `pages
        <https://developer.webex.com/docs/basics#pagination>`_.

        * Searching and viewing locations in your organization requires an administrator or location administrator auth
        token with any of the following scopes: `spark-admin:locations_read`, `spark-admin:people_read` or
        `spark-admin:device_read`.

        :param name: List locations whose name contains this string (case-insensitive).
        :type name: str
        :param id: List locations by ID.
        :type id: str
        :param org_id: List locations in this organization. Only admin users of another organization (such as partners)
            may use this parameter.
        :type org_id: str
        :return: Generator yielding :class:`Location` instances
        """
        if name is not None:
            params['name'] = name
        if id is not None:
            params['id'] = id
        if org_id is not None:
            params['orgId'] = org_id
        url = self.ep()
        return self.session.follow_pagination(url=url, model=Location, item_key='items', params=params)

    def create_location(self, name: str, time_zone: str, preferred_language: str, announcement_language: str,
                        address: LocationAddress, latitude: str = None, longitude: str = None, notes: str = None,
                        org_id: str = None) -> str:
        """
        Create a Location

        Create a new Location for a given organization. Only an admin in the organization can create a new Location.

        * Creating a location in your organization requires a full administrator auth token with a scope of
        `spark-admin:locations_write`.

        * Partners may specify `orgId` query parameter to create location in managed organization.

        * The following body parameters are required to create a new location:
        * `name`
        * `timeZone`
        * `preferredLanguage`
        * `address`
        * `announcementLanguage`.

        * `latitude`, `longitude` and `notes` are optional parameters to create a new location.

        * **Important:** While the `name` field supports up to 256 characters, locations that will be enabled for Webex
        Calling must have names with a maximum of 80 characters. If you plan to enable calling for this location,
        ensure the name does not exceed 80 characters to maintain compatibility with Control Hub and calling features.

        :param name: The name of the location. Supports up to 256 characters, but locations enabled for Webex Calling
            are limited to 80 characters maximum.
        :type name: str
        :param time_zone: Time zone associated with this location, refer to this `link
            <https://developer.webex.com/docs/api/guides/webex-for-broadworks-developers-guide#webex-meetings-site-timezone>`_ for format.
        :type time_zone: str
        :param preferred_language: Default email language.
        :type preferred_language: str
        :param announcement_language: Location's phone announcement language.
        :type announcement_language: str
        :param address: The address of the location.
        :type address: LocationAddress
        :param latitude: Latitude
        :type latitude: str
        :param longitude: Longitude
        :type longitude: str
        :param notes: Notes
        :type notes: str
        :param org_id: Create a location common attribute for this organization.
        :type org_id: str
        :rtype: str
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        body: dict[str, Any] = dict()
        body['name'] = name
        body['timeZone'] = time_zone
        body['preferredLanguage'] = preferred_language
        body['announcementLanguage'] = announcement_language
        body['address'] = address.model_dump(mode='json', by_alias=True, exclude_none=True)
        if latitude is not None:
            body['latitude'] = latitude
        if longitude is not None:
            body['longitude'] = longitude
        if notes is not None:
            body['notes'] = notes
        url = self.ep()
        data = super().post(url, params=params, json=body)
        r = data['id']
        return r

    def delete_location(self, location_id: str, org_id: str = None) -> None:
        """
        Delete Location

        Delete a location, by ID.

        * Specify the location ID in the `locationId` parameter in the URI.

        * Deleting a location in your organization requires a full administrator auth token with a scope of
        `spark-admin:locations_write`.

        * NOTE: Disabling Webex Calling for a Webex Calling enabled location is required prior to deleting a location.

        :param location_id: A unique identifier for the location.
        :type location_id: str
        :param org_id: Specify the organization for the location to be deleted.
        :type org_id: str
        :rtype: None
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        url = self.ep(f'{location_id}')
        super().delete(url, params=params)

    def get_location_details(self, location_id: str, org_id: str = None) -> Location:
        """
        Get Location Details

        Shows details for a location, by ID.

        * Specify the location ID in the `locationId` parameter in the URI.

        * Use query parameter `orgId` to filter the result set by organization(optional).

        * Searching and viewing location in your organization requires an administrator or location administrator auth
        token with any of the following scopes:

        * `spark-admin:locations_read`
        * `spark-admin:people_read`
        * `spark-admin:device_read`

        :param location_id: A unique identifier for the location.
        :type location_id: str
        :param org_id: Get location common attributes for this organization.
        :type org_id: str
        :rtype: :class:`Location`
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        url = self.ep(f'{location_id}')
        data = super().get(url, params=params)
        r = Location.model_validate(data)
        return r

    def update_location(self, location_id: str, name: str = None, time_zone: str = None,
                        preferred_language: str = None, address: LocationAddress = None, org_id: str = None) -> None:
        """
        Update a Location

        Update details for a location, by ID.

        * Updating a location in your organization requires a full administrator or location administrator auth token
        with a scope of `spark-admin:locations_write`.

        * Specify the location ID in the `locationId` parameter in the URI.

        * Partners may specify `orgId` query parameter to update location in managed organization.

        * **Important:** While the `name` field supports up to 256 characters, locations that are enabled for Webex
        Calling must have names with a maximum of 80 characters. If the location is enabled for calling, ensure the
        name does not exceed 80 characters to maintain compatibility with Control Hub and calling features.

        :param location_id: Update location common attributes for this location.
        :type location_id: str
        :param name: The name of the location. Supports up to 256 characters, but locations enabled for Webex Calling
            are limited to 80 characters maximum.
        :type name: str
        :param time_zone: Time zone associated with this location, refer to this `link
            <https://developer.webex.com/docs/api/guides/webex-for-broadworks-developers-guide#webex-meetings-site-timezone>`_ for format.
        :type time_zone: str
        :param preferred_language: Default email language.
        :type preferred_language: str
        :param address: The address of the location. Once PSTN connectivity is set up for a location, please go to the
            `Update the Emergency Address of a Location
            <https://developer.webex.com/docs/api/v1/pstn/update-the-emergency-address-of-a-location>`_ API to update the location address.
        :type address: LocationAddress
        :param org_id: Update location common attributes for this organization.
        :type org_id: str
        :rtype: None
        """
        params: dict[str, Any] = dict()
        if org_id is not None:
            params['orgId'] = org_id
        body: dict[str, Any] = dict()
        if name is not None:
            body['name'] = name
        if time_zone is not None:
            body['timeZone'] = time_zone
        if preferred_language is not None:
            body['preferredLanguage'] = preferred_language
        if address is not None:
            body['address'] = address.model_dump(mode='json', by_alias=True, exclude_none=True)
        url = self.ep(f'{location_id}')
        super().put(url, params=params, json=body)

    def list_location_floors(self, location_id: str) -> builtins.list[Floor]:
        """
        List location floors.
        Requires an administrator auth token with the `spark-admin:locations_read` scope.

        :param location_id: A unique identifier for the location.
        :type location_id: str
        :rtype: list[Floor]
        """
        url = self.ep(f'{location_id}/floors')
        data = super().get(url)
        r = TypeAdapter(list[Floor]).validate_python(data['items'])
        return r

    def create_location_floor(self, location_id: str, floor_number: int, display_name: str = None) -> Floor:
        """
        Create a Location Floor

        Create a new floor in the given location. The `displayName` parameter is optional, and omitting it will result
        in the creation of a floor without that value set.
        Requires an administrator auth token with the `spark-admin:locations_write` scope.

        :param location_id: A unique identifier for the location.
        :type location_id: str
        :param floor_number: The floor number.
        :type floor_number: int
        :param display_name: The floor display name.
        :type display_name: str
        :rtype: :class:`Floor`
        """
        body: dict[str, Any] = dict()
        body['floorNumber'] = floor_number
        if display_name is not None:
            body['displayName'] = display_name
        url = self.ep(f'{location_id}/floors')
        data = super().post(url, json=body)
        r = Floor.model_validate(data)
        return r

    def delete_location_floor(self, location_id: str, floor_id: str) -> None:
        """
        Delete a Location Floor

        Deletes a floor, by ID.
        Requires an administrator auth token with the `spark-admin:locations_write` scope.

        :param location_id: A unique identifier for the location.
        :type location_id: str
        :param floor_id: A unique identifier for the floor.
        :type floor_id: str
        :rtype: None
        """
        url = self.ep(f'{location_id}/floors/{floor_id}')
        super().delete(url)

    def get_location_floor_details(self, location_id: str, floor_id: str) -> Floor:
        """
        Get Location Floor Details

        Shows details for a floor, by ID. Specify the floor ID in the `floorId` parameter in the URI.
        Requires an administrator auth token with the `spark-admin:locations_read` scope.

        :param location_id: A unique identifier for the location.
        :type location_id: str
        :param floor_id: A unique identifier for the floor.
        :type floor_id: str
        :rtype: :class:`Floor`
        """
        url = self.ep(f'{location_id}/floors/{floor_id}')
        data = super().get(url)
        r = Floor.model_validate(data)
        return r

    def update_location_floor(self, location_id: str, floor_id: str, floor_number: int,
                              display_name: str = None) -> Floor:
        """
        Update a Location Floor

        Updates details for a floor, by ID. Specify the floor ID in the `floorId` parameter in the URI. Include all
        details for the floor returned by a previous call to `Get Location Floor Details
        <https://developer.webex.com/docs/api/v1/locations/get-location-floor-details>`_. Omitting the optional
        `displayName` field will result in that field no longer being defined for the floor.
        Requires an administrator auth token with the `spark-admin:locations_write` scope.

        :param location_id: A unique identifier for the location.
        :type location_id: str
        :param floor_id: A unique identifier for the floor.
        :type floor_id: str
        :param floor_number: The floor number.
        :type floor_number: int
        :param display_name: The floor display name.
        :type display_name: str
        :rtype: :class:`Floor`
        """
        body: dict[str, Any] = dict()
        body['floorNumber'] = floor_number
        if display_name is not None:
            body['displayName'] = display_name
        url = self.ep(f'{location_id}/floors/{floor_id}')
        data = super().put(url, json=body)
        r = Floor.model_validate(data)
        return r
