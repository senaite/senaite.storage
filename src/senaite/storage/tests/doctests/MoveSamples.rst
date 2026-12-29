Move Samples
------------

Stored samples can be moved to another samples container in one step. The
samples stay stored and keep their storage expiry date.

Running this test from the buildout directory:

    bin/test test_textual_doctests -t MoveSamples

Test Setup
..........

Needed Imports:

    >>> import json
    >>> from bika.lims import api
    >>> from bika.lims.utils.analysisrequest import create_analysisrequest
    >>> from bika.lims.utils.analysisrequest import create_partition
    >>> from bika.lims.workflow import doActionFor as do_action_for
    >>> from bika.lims.workflow import isTransitionAllowed
    >>> from DateTime import DateTime
    >>> from plone.app.testing import setRoles
    >>> from plone.app.testing import TEST_USER_ID
    >>> from senaite.core.api.snapshot import get_snapshots
    >>> from senaite.core.catalog import SAMPLE_CATALOG
    >>> from senaite.storage import api as sapi
    >>> from senaite.storage.browser.container.move_samples import MoveSamplesView
    >>> from senaite.storage.catalog import STORAGE_CATALOG
    >>> from senaite.storage.upgrade.v02_07_000 import \
    ...     setup_move_sample_transition
    >>> from zope.i18n import translate

Functional Helpers:

    >>> def new_sample(services, client, contact, sampletype):
    ...     values = {
    ...         "Client": client.UID(),
    ...         "Contact": contact.UID(),
    ...         "DateSampled": date_now,
    ...         "SampleType": sampletype.UID()}
    ...     service_uids = map(api.get_uid, services)
    ...     return create_analysisrequest(client, request, values, service_uids)

    >>> def new_received_sample():
    ...     sample = new_sample([Cu], client, contact, sampletype)
    ...     transitioned = do_action_for(sample, "receive")
    ...     return sample

    >>> def get_alpha_position(container, sample):
    ...     position = container.get_object_position(sample)
    ...     return container.position_to_alpha(*position)

Variables:

    >>> portal = self.portal
    >>> request = self.request
    >>> setup = api.get_setup()
    >>> date_now = DateTime().strftime("%Y-%m-%d")
    >>> storage = portal.senaite_storage

We need to create some basic objects for the test:

    >>> setRoles(portal, TEST_USER_ID, ["LabManager"])
    >>> client = api.create(portal.clients, "Client", Name="Happy Hills", ClientID="HH")
    >>> contact = api.create(client, "Contact", Firstname="Rita", Lastname="Mohale")
    >>> sampletype = api.create(portal.setup.sampletypes, "SampleType", title="Water", Prefix="W")
    >>> labcontact = api.create(setup.bika_labcontacts, "LabContact", Firstname="Lab", Lastname="Manager")
    >>> department = api.create(portal.setup.departments, "Department", title="Chemistry", Manager=labcontact)
    >>> category = api.create(portal.setup.analysiscategories, "AnalysisCategory", title="Metals", Department=department)
    >>> Cu = api.create(setup.bika_analysisservices, "AnalysisService", title="Copper", Keyword="Cu", Price="15", Category=category.UID())

Storage setup
.............

    >>> sf = api.create(storage, "StorageFacility", title="Storage Facility")
    >>> sp = api.create(sf, "StoragePosition", title="Room A")
    >>> sc = api.create(sp, "StorageContainer", title="Freezer A", Rows=1, Columns=2)
    >>> box1 = api.create(sc, "StorageSamplesContainer", title="Box 1", Rows=2, Columns=2)
    >>> box2 = api.create(sc, "StorageSamplesContainer", title="Box 2", Rows=2, Columns=2)

Only stored samples can be moved:

    >>> sample = new_received_sample()
    >>> isTransitionAllowed(sample, "move_sample")
    False

    >>> sapi.move_samples([sample], box2)
    False

    >>> box1.add_object_at(sample, 1, 1)
    True

    >>> isTransitionAllowed(sample, "move_sample")
    True


Move a sample to another container
..................................

    >>> expiry_date = DateTime() + 30
    >>> sample.setStorageExpiryDate(expiry_date)
    >>> date_stored = sample.getDateStored()

    >>> sapi.move_samples([sample], box2)
    True

The sample is in the first free position of the new container:

    >>> sapi.get_storage_sample(sample) == box2
    True

    >>> get_alpha_position(box2, sample)
    'A1'

The position in the previous container is free again:

    >>> box1.has_object(sample)
    False

    >>> box1.get_samples_utilization(), box2.get_samples_utilization()
    (0, 1)

    >>> sc.get_samples_utilization()
    1

The sample stays stored and keeps its dates:

    >>> api.get_workflow_status_of(sample)
    'stored'

    >>> sample.getStorageExpiryDate() == expiry_date
    True

    >>> sample.getDateStored() == date_stored
    True

The samples listings show the new container:

    >>> brain = api.search({"UID": api.get_uid(sample)}, SAMPLE_CATALOG)[0]
    >>> brain.getSamplesContainerID == api.get_id(box2)
    True


The move is recorded
....................

The history of the sample tells from where to where it was moved:

    >>> entry = api.get_review_history(sample)[0]
    >>> entry["action"], entry["review_state"], entry["actor"] == TEST_USER_ID
    ('move_sample', 'stored', True)

    >>> entry["comments"] == "Moved from {} (B2) to {} (A1)".format(
    ...     api.get_id(box1), api.get_id(box2))
    True

The audit log of the sample as well:

    >>> metadata = get_snapshots(sample)[-1]["__metadata__"]
    >>> str(metadata["action"])
    'move_sample'

    >>> metadata["comments"] == entry["comments"]
    True

And so do the layouts in the audit log of both containers:

    >>> uid = api.get_uid(sample)
    >>> def get_audited_uids(container):
    ...     layout = get_snapshots(container)[-1]["positions_layout"]
    ...     return [item["uid"] for item in layout if item["uid"]]

    >>> uid in get_audited_uids(box1), uid in get_audited_uids(box2)
    (False, True)


Free positions are checked first
................................

    >>> samples = [new_received_sample() for num in range(4)]
    >>> all([box1.add_object(obj) for obj in samples])
    True

Three positions are left in the target, but four samples have to be moved. None
of them is moved:

    >>> len(box2.get_available_positions())
    3

    >>> sapi.move_samples(samples, box2)
    False

    >>> box1.get_samples_utilization(), box2.get_samples_utilization()
    (4, 1)

Three samples fit in, and they fill up the free positions in order:

    >>> sapi.move_samples(samples[:3], box2)
    True

    >>> [get_alpha_position(box2, obj) for obj in samples[:3]]
    ['A2', 'B1', 'B2']

    >>> box2.is_full()
    True

    >>> sapi.move_samples(samples[3:], box2)
    False

Nothing is moved if one of the samples can not be moved, e.g. because it is in
the target container already:

    >>> sapi.move_samples([samples[0], samples[3]], box1)
    False

    >>> box2.has_object(samples[0])
    True

A taken position is not overwritten:

    >>> box1.move_object_at(samples[0], *box1.get_object_position(samples[3]))
    False

Samples can not be moved to an inactive container:

    >>> transitioned = do_action_for(box1, "deactivate")
    >>> sapi.move_samples([samples[0]], box1)
    False

    >>> transitioned = do_action_for(box1, "activate")


Samples can still be retrieved after a move
...........................................

    >>> transitioned = do_action_for(sample, "recover")
    >>> api.get_workflow_status_of(sample)
    'sample_received'

    >>> box2.has_object(sample)
    False


Primary samples without own container
.....................................

A primary sample is stored when all its partitions are stored, but it is not in
a container itself. Only the partitions can be moved:

    >>> primary = new_received_sample()
    >>> partition = create_partition(
    ...     primary, request, primary.getAnalyses(full_objects=True))
    >>> box1.add_object(partition)
    True

    >>> api.get_workflow_status_of(primary)
    'stored'

    >>> isTransitionAllowed(primary, "move_sample")
    False

    >>> isTransitionAllowed(partition, "move_sample")
    True


Move samples view
.................

    >>> def submit(samples, container=None):
    ...     req = self.request.clone()
    ...     req.form = {
    ...         "uids": ",".join(map(api.get_uid, samples)),
    ...         "submitted": "1",
    ...         "button_move": "1",
    ...         "target_container": container and api.get_uid(container) or "",
    ...     }
    ...     view = MoveSamplesView(box2, req)
    ...     view.template = lambda: "FORM"
    ...     view.redirect = lambda **kw: kw["message"]
    ...     view.add_status_message = messages.append_message
    ...     return view()

    >>> class Messages(list):
    ...     def append_message(self, message, level="info"):
    ...         self.append(message)
    >>> messages = Messages()

The current container is not offered as target if all the samples are in it:

    >>> def get_targets(samples):
    ...     req = self.request.clone()
    ...     req.form = {"uids": ",".join(map(api.get_uid, samples))}
    ...     view = MoveSamplesView(portal, req)
    ...     attributes = view.get_reference_widget_attributes("target")
    ...     query = json.loads(attributes["data-query"])
    ...     # parse the values like the search endpoint of the widget
    ...     query = dict([(str(key), api.parse_json(value, value))
    ...                   for key, value in query.items()])
    ...     query["sort_order"] = str(query["sort_order"])
    ...     brains = api.search(query, STORAGE_CATALOG)
    ...     return [str(brain.Title) for brain in brains]

    >>> freezer = api.create(sp, "StorageContainer", title="Freezer B", Rows=1, Columns=1)
    >>> box3 = api.create(freezer, "StorageSamplesContainer", title="Box 3", Rows=1, Columns=1)

    >>> get_targets([partition])
    ['Box 2', 'Box 3']

    >>> get_targets([samples[0], samples[1]])
    ['Box 1', 'Box 3']

All containers are offered if the samples are in different containers:

    >>> get_targets([partition, samples[0]])
    ['Box 1', 'Box 2', 'Box 3']

Full containers are not offered:

    >>> box3.add_object(new_received_sample())
    True

    >>> get_targets([partition])
    ['Box 2']

The form is shown again if no container is selected:

    >>> submit(samples[:1])
    'FORM'
    >>> print(translate(messages.pop()))
    Please select a container

Or if the container has not enough free positions:

    >>> submit([partition, samples[3]], box2)
    'FORM'
    >>> print(translate(messages.pop()))
    Not enough free positions in the selected container: 1 available, 2 required

    >>> submit(samples[:1], box2)
    'FORM'
    >>> print(translate(messages.pop()))
    The samples are already in the selected container

The samples are moved otherwise:

    >>> message = translate(submit(samples[:1], box1))
    >>> message.startswith("Moved 1 samples to Storage Facility > Room A")
    True

    >>> box1.has_object(samples[0])
    True


Existing installations
......................

The upgrade step adds the transition to the workflow:

    >>> workflow = portal.portal_workflow.senaite_sample_workflow
    >>> workflow.states.stored.transitions = ("recover", "detach", "dispatch")
    >>> isTransitionAllowed(samples[0], "move_sample")
    False

    >>> setup_move_sample_transition(portal.portal_setup)
    >>> isTransitionAllowed(samples[0], "move_sample")
    True
