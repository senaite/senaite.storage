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

from bika.lims import api
from bika.lims.api.snapshot import pause_snapshots_for
from bika.lims.api.snapshot import resume_snapshots_for
from bika.lims.interfaces import IAnalysis
from bika.lims.utils import changeWorkflowState
from bika.lims.workflow import doActionFor as do_action_for
from senaite.core.workflow import SAMPLE_WORKFLOW
from senaite.storage.config import PRODUCT_NAME
from senaite.storage import api as _api


def is_store_primary_enabled():
    """Returns whether the transition 'store' must be automatically triggered
    for primary sample when all its partitions have been stored
    """
    key = "{}.store_primary".format(PRODUCT_NAME)
    return api.get_registry_record(key, default=True)


def is_recover_primary_enabled():
    """Returns whether the 'recover' (retrieve) transition must be
    automatically triggered for primary sample when all its partitions
    have been retrieved
    """
    key = "{}.recover_primary".format(PRODUCT_NAME)
    return api.get_registry_record(key, default=True)


def retrieve_if_stored(sample):
    """Retrieves the sample from its storage container if it is stored
    """
    state = api.get_workflow_status_of(sample)
    if state == "stored":
        do_action_for(sample, "recover")


def before_dispatch(sample):
    """Event triggered before "dispatch" transition takes place for a given sample
    """
    retrieve_if_stored(sample)


def before_dispose(sample):
    """Event triggered before "dispose" transition takes place for a sample
    """
    retrieve_if_stored(sample)


def after_store(sample):
    """Event triggered after "store" transition takes place for a given sample
    """
    # clear retrieve reason from previous store/retrieve cycle
    sample.setRetrieveReason("")

    if not is_store_primary_enabled():
        return

    # auto-store the primary sample if all its partitions are stored
    primary = sample.getParentAnalysisRequest()
    if not primary:
        return

    # Do not store primary if it has it's own analyses assigned
    analyses = filter(IAnalysis.providedBy, primary.objectValues())
    if len(analyses) > 0:
        return

    # Store primary sample if its partitions have been stored
    parts = primary.getDescendants()

    # Partitions in some statuses won't be considered
    skip = ["cancelled", "stored", "retracted", "rejected"]
    parts = filter(lambda part: api.get_review_status(part) not in skip, parts)
    if not parts:
        # There are no partitions left, transition the primary
        do_action_for(primary, "store")


def after_recover(sample):
    """Retrieves the sample from its storage container. Unassigns it and
    transitions the sample to its previous state before it was stored
    """
    # remove the sample from the container
    _api.remove_sample_from_container(sample)

    # clear the storage expiry date
    sample.setStorageExpiryDate(None)

    # Transition the sample to the state before it was stored
    previous_state = api.get_previous_worfklow_status_of(
        sample, skip=("stored", ), default="sample_due")
    # Note: we pause the snapshots here because events are fired next
    pause_snapshots_for(sample)
    changeWorkflowState(sample, SAMPLE_WORKFLOW, previous_state)
    resume_snapshots_for(sample)

    # Reindex the sample
    sample.reindexObject()

    if not is_recover_primary_enabled():
        # Do not auto-retrieve the primary, if any
        return

    # If the sample is a partition, try to promote to the primary
    primary = sample.getParentAnalysisRequest()
    if not primary:
        return

    # Retrieve primary sample if all its partitions have been retrieved
    parts = primary.getDescendants()

    # Partitions in some statuses won't be considered.
    skip = ["cancelled", "stored", "retracted", "rejected"]
    parts = filter(lambda part: api.get_review_status(part) in skip, parts)
    if not parts:
        # There are no partitions left, transition the primary
        do_action_for(primary, "recover")
