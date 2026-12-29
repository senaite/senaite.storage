# -*- coding: utf-8 -*-
#
# This file is part of SENAITE.STORAGE.
#
# SENAITE.STORAGE is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by the Free
# Software Foundation, version 2.
#
# This program is distributed in the hope that it will be useful, but WITHOUT
# ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS
# FOR A PARTICULAR PURPOSE. See the GNU General Public License for more
# details.
#
# You should have received a copy of the GNU General Public License along with
# this program; if not, write to the Free Software Foundation, Inc., 51
# Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.
#
# Copyright 2019-2024 by it's authors.
# Some rights reserved, see README and LICENSE.


import json

from bika.lims import api
from bika.lims.workflow import isTransitionAllowed
from Products.Five.browser.pagetemplatefile import ViewPageTemplateFile
from senaite.storage import api as sapi
from senaite.storage import senaiteMessageFactory as _
from senaite.storage.browser.container.store_samples import StoreSamplesView
from senaite.storage.interfaces import IStorageSamplesContainer


class MoveSamplesView(StoreSamplesView):
    """Move Samples view

    Allows to move preselected stored samples to another container
    """
    template = ViewPageTemplateFile("templates/move_samples.pt")

    def __call__(self):
        form = self.request.form

        # Form submit toggle
        form_submitted = form.get("submitted", False)
        form_move = form.get("button_move", False)
        form_cancel = form.get("button_cancel", False)

        # Handle cancel
        if form_submitted and form_cancel:
            return self.redirect(message=_("Sample moving cancelled"))

        samples = self.get_samples()
        if not samples:
            return self.redirect(
                message=_("No samples selected that can be moved"),
                level="warning")

        # Handle move
        if form_submitted and form_move:
            return self.handle_move(samples)

        return self.template()

    def handle_move(self, samples):
        """Move the samples to the selected container
        """
        container = self.get_target_container()
        if container is None:
            return self.render_error(_("Please select a container"))

        # Leave the samples that are in the container already where they are
        samples = [sample for sample in samples
                   if not container.has_object(sample)]
        if not samples:
            return self.render_error(
                _("The samples are already in the selected container"))

        if container.is_full():
            return self.render_error(_("The selected container is full"))

        moved = sapi.move_samples(samples, container)
        if not moved:
            return self.render_error(_("The samples could not be moved"))

        self.add_status_message(_(
            "Moved ${count} samples to ${container}: ${ids}",
            mapping={
                "count": str(len(moved)),
                "container": api.safe_unicode(container.get_full_title()),
                "ids": ", ".join(map(api.get_id, moved)),
            }))

        remaining = [sample for sample in samples if sample not in moved]
        if not remaining:
            return self.redirect()

        # Show the form again with the samples that are left
        url = "{}/{}?uids={}".format(
            self.back_url, self.__name__,
            ",".join(map(api.get_uid, remaining)))
        message = _(
            "${count} samples were not moved. Please select another container",
            mapping={"count": str(len(remaining))})
        return self.redirect(redirect_url=url, message=message,
                             level="warning")

    def render_error(self, message):
        """Render the form again with the error message
        """
        self.add_status_message(message, level="error")
        return self.template()

    def get_samples(self):
        """Returns the samples from the request that can be moved
        """
        samples = self.get_objects_from_request()
        return [sample for sample in samples
                if isTransitionAllowed(sample, "move_sample")]

    def get_target_query(self):
        """Returns the catalog query for the containers to choose from

        The widget neither sends `False` nor nested values. They are passed as
        JSON strings, which are parsed by the search endpoint
        """
        query = {
            "portal_type": ["StorageSamplesContainer"],
            "is_full": json.dumps(False),
            "review_state": "active",
            "sort_on": "getId",
            "sort_order": "ascending",
        }
        # Leave out the current container if all the samples are in the same
        containers = map(sapi.get_storage_sample, self.get_samples())
        uids = set(map(api.get_uid, containers))
        if len(uids) == 1:
            query["UID"] = json.dumps({"not": uids.pop()})
        return query

    def get_target_columns(self):
        """Returns the columns to display for the containers to choose from
        """
        return [{
            "name": "id",
            "label": _("Id"),
            "width": 10,
        }, {
            "name": "get_full_title",
            "label": _("Container path"),
            "width": 70,
        }, {
            "name": "get_available_positions_count",
            "label": _("Free positions"),
            "width": 20,
        }]

    def get_reference_widget_attributes(self, name, obj=None):
        """Return input widget attributes for the ReactJS component
        """
        attributes = super(
            MoveSamplesView, self).get_reference_widget_attributes(name, obj)
        attributes["data-query"] = json.dumps(self.get_target_query())
        attributes["data-columns"] = json.dumps(self.get_target_columns())
        return attributes

    def get_target_container(self):
        """Returns the selected samples container
        """
        uid = self.request.form.get("target_container", "")
        if not api.is_uid(uid):
            return None
        container = self.get_object_by_uid(uid)
        if not IStorageSamplesContainer.providedBy(container):
            return None
        return container

    def get_samples_data(self):
        """Returns the data of the samples to be moved
        """
        for sample in self.get_samples():
            container = sapi.get_storage_sample(sample)
            row, column = container.get_object_position(sample)
            yield {
                "uid": api.get_uid(sample),
                "title": api.get_title(sample),
                "url": api.get_url(sample),
                "sample_type": sample.getSampleTypeTitle(),
                "container": container.get_full_title(),
                "container_url": api.get_url(container),
                "position": container.position_to_alpha(row, column),
            }
