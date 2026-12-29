# -*- coding: utf-8 -*-

from bika.lims import api
from bika.lims import workflow as wf
from bika.lims.interfaces import IAnalysisRequest
from plone.autoform import directives
from Products.CMFCore.indexing import processQueue
from senaite.core.catalog import SAMPLE_CATALOG
from senaite.storage import api as sapi
from senaite.storage import logger
from senaite.storage import senaiteMessageFactory as _
from senaite.storage.catalog import STORAGE_CATALOG
from senaite.storage.content.storage_layout_container import \
    IStorageLayoutContainerSchema
from senaite.storage.content.storage_layout_container import \
    StorageLayoutContainer
from senaite.storage.interfaces import IStorageSamplesContainer
from zope import schema
from zope.interface import implementer
from zope.lifecycleevent import modified


class IStorageSamplesContainerSchema(IStorageLayoutContainerSchema):

    title = schema.TextLine(
        title=_(
            u"title_storage_samples_container_title",
            default=u"Name"
        ),
        required=True,
    )

    description = schema.Text(
        title=_(
            u"title_storage_samples_container_description",
            default=u"Description"
        ),
        required=False,
    )

    directives.order_after(rows="description")
    directives.order_after(columns="rows")

    # hide internal fields
    directives.omitted("positions_layout")
    directives.omitted("available_positions")


@implementer(IStorageSamplesContainer, IStorageSamplesContainerSchema)
class StorageSamplesContainer(StorageLayoutContainer):
    """Container for the storage of samples
    """
    _catalogs = [STORAGE_CATALOG]

    default_samples_capacity = 1

    def is_object_allowed(self, object_brain_uid):
        """Returns whether the type of object can be stored or not in this
        container. This function returns true if the object is allowed, even
        if the container already contains the object
        """
        # TODO Filer by sample type, volume, etc.
        # Only objects from IAnalysisRequest are allowed
        obj = api.get_object(object_brain_uid)
        return IAnalysisRequest.providedBy(obj)

    def add_object_at(self, object_brain_uid, row, column):
        """Adds an sample to the specified position. If an object already exists
        at the given position, return False.
        """
        if not self.can_add_object(object_brain_uid, row, column):
            return False

        sample = api.get_object(object_brain_uid)
        stored = super(StorageSamplesContainer, self).add_object_at(
            sample, row, column)
        if not stored:
            return False

        # Transition the sample to "stored". If not allowed, release the
        # position through the base class, so the rollback is not audited
        # as a retrieval
        sample = api.get_object(sample)
        success, message = wf.doActionFor(sample, "store")
        if not success:
            logger.warn("Cannot store {} in {}: {}. Position released"
                        .format(api.get_id(sample), self.getId(), message))
            super(StorageSamplesContainer, self).remove_object(sample)
            return False

        # Reindex and take an audit log snapshot of the new layout. The
        # sample-position link exists nowhere else
        modified(self)
        return stored

    def remove_object(self, object_brain_uid, notify_parent=True):
        """Removes the object from the container, if in there
        """
        removed = super(StorageSamplesContainer, self).remove_object(
            object_brain_uid, notify_parent=notify_parent)
        if removed:
            # Reindex and take an audit log snapshot of the new layout
            modified(self)
        return removed

    def can_move_object(self, object_brain_uid, row, column):
        """Returns whether the sample can be moved from the container it is
        stored in to the given position of this container
        """
        if not api.is_active(self):
            logger.warn("Container '{}' is not active".format(self.getId()))
            return False
        if not self.can_add_object(object_brain_uid, row, column):
            return False
        sample = api.get_object(object_brain_uid)
        return wf.isTransitionAllowed(sample, "move_sample")

    def move_object_at(self, object_brain_uid, row, column):
        """Moves a sample that is stored in another container to the given
        position of this container. The sample stays `stored` and keeps its
        storage expiry date
        """
        if not self.can_move_object(object_brain_uid, row, column):
            return False

        sample = api.get_object(object_brain_uid)
        source = sapi.get_storage_sample(sample)
        source_position = source.get_object_position(sample)

        # Transition first: nothing is changed yet if it fails
        comment = "Moved from {} ({}) to {} ({})".format(
            api.get_id(source), source.position_to_alpha(*source_position),
            api.get_id(self), self.position_to_alpha(row, column))
        wf_tool = api.get_tool("portal_workflow")
        wf_tool.doActionFor(sample, "move_sample", comment=comment)

        # Bypass `add_object_at` of this class, that stores the sample
        source.remove_object(sample)
        super(StorageSamplesContainer, self).add_object_at(
            sample, row, column)

        # Reindex and take an audit log snapshot of the new layout
        modified(self)

        # Update the container of the sample in the catalog. It is looked up in
        # the storage catalog, so the containers have to be indexed first
        processQueue()
        sample.reindexObject()
        return True

    def has_samples(self):
        """Returns whether this sample container contains samples or not
        """
        return len(self.get_samples_uids()) > 0

    def get_samples_uids(self):
        """Returns the uids of the samples this container contains
        """
        uids = map(lambda item: item.get("uid", ""), self.getPositionsLayout())
        return filter(api.is_uid, uids)

    def get_samples(self, as_brains=False):
        samples_uids = self.get_samples_uids()
        if not samples_uids:
            return []
        query = dict(portal_type="AnalysisRequest", UID=samples_uids)
        brains = api.search(query, SAMPLE_CATALOG)
        if as_brains:
            return brains
        return map(api.get_object, brains)

    # TODO Finish this (index and searches are still missing)
    def get_sample_types_uids(self):
        """Returns the uids of the samples types of the samples this container
        contains, if any. This is mostly used for suggest searches with
        ZCTextIndex, that gives a higher score when the term is found more than
        once. Hence the list may contain duplicates
        """
        samples_uids = self.get_samples_uids()
        if not samples_uids:
            return []
        query = dict(UID=samples_uids)
        brains = api.search(query, SAMPLE_CATALOG)
        return map(lambda brain: brain.getSampleTypeUID, brains)
