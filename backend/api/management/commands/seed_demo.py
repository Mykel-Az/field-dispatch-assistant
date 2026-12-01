"""Fill a development database with demo data, so the dispatcher UI has something to show.

    python manage.py seed_demo                 # one organization, ~25 jobs, every status
    python manage.py seed_demo --bulk 70       # plus 70 more jobs, to try pagination (50 per page)
    python manage.py seed_demo --reset         # wipe the demo organizations first, then seed

Everything goes through the real services (create_job, transition), so every job has a
genuine status history. Dates are relative to today, so the date filter always has data.
Hours are the organization's local clock (Central), the same clock the app shows.

Refuses to run unless DEBUG is on (so it can never fill production), unless --force.
Geocoding always uses the fake geocoder: no network, and two addresses are rigged to fail
so the "location needs attention" flag has something to show.
"""

import datetime
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.test import override_settings
from django.utils import timezone

from api.models import (
    CustomUser,
    Job,
    JobStatusHistory,
    Organization,
    Skill,
    Technician,
)
from api.services import jobs as svc

PASSWORD = "Demo-Passw0rd!"
CENTRAL = ZoneInfo("America/Chicago")
ORG_NAME = "Brightline Service Co."
OTHER_ORG_NAME = "Northwind Repairs (other organization)"

# Kinds of work this organization added itself (custom skills, ADR-035 and ADR-037).
POOL = "Pool maintenance"
SOLAR = "Solar panel installation"
CUSTOM_SKILLS = [POOL, SOLAR]

# (email, full name, role, skills)
STAFF = [
    # head@other.example is the other organization, so it shows up in the org switcher. The others are
    ("head@demo.example", "Priya Nair", "head_dispatcher", None),
    ("dispatcher@demo.example", "Alex Morgan", "dispatcher", None),
    ("jordan@demo.example", "Jordan Lee", "dispatcher", None),
    (
        "dana@demo.example",
        "Dana Reyes",
        "technician",
        ["Heating & Air Conditioning", "Electricians"],
    ),
    ("tomas@demo.example", "Tomás Silva", "technician", ["Appliances and Repair"]),
    (
        "aisha@demo.example",
        "Aisha Bello",
        "technician",
        ["Electricians", "Heating & Air Conditioning"],
    ),
    (
        "marcus@demo.example",
        "Marcus Chen",
        "technician",
        ["Heating & Air Conditioning", "Electricians", "Appliances and Repair"],
    ),
    # The other trades, so every kind of work has someone who can do it. Two technicians
    # carry a kind of work this organization added itself (a custom skill).
    (
        "kofi@demo.example",
        "Kofi Mensah",
        "technician",
        ["Plumbers", "Contractors & Handymen"],
    ),
    (
        "lena@demo.example",
        "Lena Park",
        "technician",
        ["Locksmiths", "Contractors & Handymen"],
    ),
    (
        "ravi@demo.example",
        "Ravi Patel",
        "technician",
        ["Painters", "Contractors & Handymen"],
    ),
    ("sofia@demo.example", "Sofia Alvarez", "technician", ["Home Cleaning", POOL]),
    ("ben@demo.example", "Ben Okoro", "technician", ["Roofing", SOLAR]),
    # Nobody here does Movers: the piano job stays in the queue and shows why.
    ("grace@demo.example", "Grace Adu", "technician", ["Tree Services", "Landscaping"]),
]

# Paths a job walks through. "assigned" needs a technician; the others may carry ":reason".
UNASSIGNED, ASSIGNED = [], ["assigned"]
ONGOING = ["assigned", "ongoing"]
COMPLETED = ["assigned", "ongoing", "completed"]
CANCEL_QUEUED = ["canceled:Customer rescheduled"]

# day offset, title, customer, category, address, zip, start hour (UTC), hours, urgent,
# technician key, path, phone, description
JOBS = [
    # yesterday: finished work, for the history
    (
        -1,
        "Replace condenser fan motor",
        "Harper Row Lofts",
        "hvac",
        "510 E 6th St",
        "78701",
        8,
        2,
        False,
        "dana",
        COMPLETED,
        "512-555-0141",
        "Fan motor seized. Part ordered and on the truck.",
    ),
    (
        -1,
        "Outlet sparking in kitchen",
        "Joy Mensah",
        "electrical",
        "2301 Rio Grande St",
        "78705",
        9,
        2,
        False,
        "aisha",
        COMPLETED,
        "512-555-0178",
        "",
    ),
    (
        -1,
        "Washer not draining",
        "Carl Nguyen",
        "appliance",
        "4410 Duval St",
        "78751",
        10,
        2,
        False,
        "tomas",
        ASSIGNED
        + [
            "ongoing",
            "incomplete:Not viable: customer not home, no answer after 20 minutes",
        ],
        None,
        "",
    ),
    (
        -1,
        "Install ceiling fans (3)",
        "Lakeview Dental",
        "electrical",
        "1200 Barton Springs Rd",
        "78704",
        13,
        3,
        False,
        "marcus",
        ASSIGNED + ["ongoing", "incomplete:Needs a taller ladder, returning tomorrow"],
        "512-555-0112",
        "Three fans, 12 ft ceilings.",
    ),
    (
        -1,
        "Furnace tune-up",
        "Ruth Adler",
        "hvac",
        "9 Mesa Dr",
        "78731",
        14,
        1,
        False,
        None,
        CANCEL_QUEUED,
        None,
        "",
    ),
    # today: a busy board
    (
        0,
        "AC not cooling",
        "Maya Okafor",
        "hvac",
        "1204 Congress Ave",
        "78701",
        9,
        2,
        True,
        None,
        UNASSIGNED,
        "512-555-0190",
        "Unit blowing warm air since last night. Elderly resident at home.",
    ),
    (
        0,
        "Dishwasher leaking",
        "Ben Alvarez",
        "appliance",
        "17 Oak Hollow Ln",
        "78745",
        8,
        2,
        False,
        "tomas",
        ONGOING,
        "512-555-0123",
        "",
    ),
    (
        0,
        "Replace main service panel and relocate meter base",
        "Lone Star Dental",
        "electrical",
        "88 Barton Springs Rd",
        "78704",
        8,
        4,
        False,
        "marcus",
        ONGOING,
        "512-555-0166",
        "200A upgrade. Utility has already scheduled the disconnect for 8:00.\nParking behind the building.",
    ),
    (
        0,
        "Thermostat replacement",
        "Harper Row Lofts",
        "hvac",
        "510 E 6th St",
        "78701",
        11,
        1,
        False,
        "dana",
        ASSIGNED,
        None,
        "",
    ),
    (
        0,
        "Refrigerator not cooling",
        "Mei Tanaka",
        "appliance",
        "301 W 2nd St",
        "78701",
        13,
        2,
        False,
        "tomas",
        ASSIGNED,
        "512-555-0155",
        "",
    ),
    (
        0,
        "Breaker keeps tripping",
        "Okonkwo Residence",
        "electrical",
        "2214 Pecan Ct",
        "78702",
        14,
        2,
        False,
        "aisha",
        ASSIGNED,
        "512-555-0132",
        "",
    ),
    (
        0,
        "Gas smell near furnace",
        "Birch Way Apartments",
        "hvac",
        "3 Birch Way",
        "78756",
        0,
        0,
        True,
        "dana",
        ASSIGNED,
        "512-555-0100",
        "Tenant reports gas smell. Shut off supply if confirmed.",
    ),
    (
        0,
        "Ice maker repair",
        "Tulip Bakery",
        "appliance",
        "812 Lavaca St",
        "78701",
        16,
        1,
        False,
        None,
        UNASSIGNED,
        None,
        "",
    ),
    (
        0,
        "Window AC install",
        "Pecan Court 4B",
        "hvac",
        "Unit 4B, Pecan Court (unfindable)",
        "78702",
        15,
        1,
        False,
        None,
        UNASSIGNED,
        None,
        "Rigged to fail geocoding: shows the location flag.",
    ),
    (
        0,
        "Water heater flush",
        "Rosa Delgado",
        "appliance",
        "55 Cedar Ln",
        "78703",
        10,
        1,
        False,
        None,
        ["canceled:Customer found another provider"],
        None,
        "",
    ),
    (
        0,
        "Garage outlet install",
        "Samir Haddad",
        "electrical",
        "92 Oak St",
        "78704",
        15,
        1,
        False,
        "aisha",
        ASSIGNED + ["canceled:Job no longer needed"],
        None,
        "",
    ),
    # tomorrow and the day after: mostly unplanned
    (
        1,
        "Annual HVAC inspection (5 units)",
        "Greenway Offices",
        "hvac",
        "700 Lavaca St",
        "78701",
        9,
        4,
        False,
        None,
        UNASSIGNED,
        "512-555-0107",
        "Five rooftop units. Access via the loading dock.",
    ),
    (
        1,
        "EV charger circuit",
        "Chen Residence",
        "electrical",
        "5 Elm St",
        "78703",
        10,
        2,
        False,
        "marcus",
        ASSIGNED,
        "512-555-0149",
        "",
    ),
    (
        1,
        "Oven won't heat",
        "Julia Park",
        "appliance",
        "22 Rainey St",
        "78701",
        9,
        1,
        False,
        "tomas",
        ASSIGNED,
        None,
        "",
    ),
    (
        1,
        "Mini-split install",
        "Santos Residence",
        "hvac",
        "1500 S Lamar Blvd",
        "78704",
        13,
        4,
        False,
        None,
        UNASSIGNED,
        "512-555-0181",
        "",
    ),
    (
        1,
        "Replace living room light fixtures",
        "Wilshire Rentals",
        "electrical",
        "31 Wilshire Blvd",
        "78722",
        15,
        1,
        False,
        None,
        UNASSIGNED,
        None,
        "",
    ),
    (
        1,
        "Cedar Lane service call",
        "Cedar Lane HOA",
        "electrical",
        "17 Cedar Ln (boom)",
        "78703",
        11,
        1,
        False,
        None,
        UNASSIGNED,
        None,
        "Rigged so the geocoder errors: shows the location flag.",
    ),
    (
        2,
        "Duct cleaning",
        "Mesa Drive Homes",
        "hvac",
        "8 Mesa Dr",
        "78731",
        9,
        3,
        False,
        None,
        UNASSIGNED,
        None,
        "",
    ),
    (
        2,
        "Dryer vent clearing",
        "Ola Bello",
        "appliance",
        "1011 E 11th St",
        "78702",
        10,
        1,
        False,
        None,
        UNASSIGNED,
        "512-555-0162",
        "",
    ),
    (
        2,
        "Smoke detector replacement",
        "Westcampus Co-op",
        "electrical",
        "600 W 28th St",
        "78705",
        14,
        1,
        False,
        None,
        UNASSIGNED,
        None,
        "",
    ),
]

# Planning scenarios: they exist to make the planner's decisions visible, so the org
# limit is 2 a day (see _create_organization) and a few jobs cannot all fit.
# day offset, title, customer, category, address, zip, start hour, hours,
# priority, "anytime" (customer free all day: the opening hours are the window),
# skills (None = the category's usual skills).
NOBODY_SKILL = (
    "Boiler (certified)"  # no demo technician has it: "Why not the others?" shows why
)
PLANNING_JOBS = [
    (1, "Water heater anode check", "Tulip Bakery", "appliance", "812 Lavaca St", "78701", 11, 1, "high", False, None),
    (1, "Smoke alarm battery swap", "Orchard Flats", "electrical", "44 Orchard Ln", "78702", 0, 0, "low", True, None),
    (2, "Rooftop unit swap", "Greenway Offices", "hvac", "700 Lavaca St", "78701", 9, 3, "high", False, None),
    (2, "Furnace not heating", "Okafor Residence", "hvac", "210 Tillery St", "78702", 8, 2, "high", False, None),
    (2, "Panel inspection", "Eastside Bakery", "electrical", "1500 E 6th St", "78702", 10, 1, "normal", False, None),
    (2, "Condenser coil cleaning", "Mesa Drive Homes", "hvac", "12 Mesa Dr", "78731", 13, 1, "normal", False, None),
    (2, "Wire a new office", "Brook & Vale Law", "electrical", "301 Brazos St", "78701", 0, 0, "low", True, None),
    (2, "Attic fan install", "Hart Residence", "electrical", "9 Rosewood Ave", "78702", 0, 0, "normal", True, None),
    (3, "Boiler inspection", "Capitol Lofts", "hvac", "1100 Red River St", "78701", 10, 2, "normal", False, [NOBODY_SKILL]),
    (3, "Duct check", "Lakeview Dental", "hvac", "1200 Barton Springs Rd", "78704", 0, 0, "normal", True, None),
    (3, "Replace GFCI outlets", "Wilshire Rentals", "electrical", "31 Wilshire Blvd", "78722", 0, 0, "low", True, None),
]  # fmt: skip

# A week of varied work, so the dashboard, the week strip, the technician loads and the
# time display all have something to show. Durations are deliberately uneven (25 minutes,
# 1 h 25 min, 2 h 30 min ...). Jobs in the past are finished or incomplete, for the history.
# day offset, title, customer, category, address, zip, start hour, window hours, minutes,
# urgent, technician key, path, custom skill (None = the category's skills), complexity
EXTRA_JOBS = [
    (-3, "Unclog kitchen drain", "Pearl Street Cafe", "plumbing", "300 Pearl St", "78703", 9, 2, 45, False, "kofi", COMPLETED, None, "minor"),
    (-3, "Re-key front door", "Maple Court", "locksmith", "88 Maple Ct", "78704", 10, 2, 30, False, "lena", COMPLETED, None, "major"),
    (-3, "Paint two bedrooms", "Singh Residence", "painting", "19 Bluff Rd", "78731", 8, 3, 330, False, "ravi", COMPLETED, None, "major"),
    (-2, "Weekly pool service", "Hillcrest Club", "other", "5 Hillcrest Dr", "78746", 9, 2, 55, False, "sofia", COMPLETED, POOL, "major"),
    (-2, "Deep clean after renovation", "Oakmont Lofts", "cleaning", "902 Oakmont Ave", "78702", 8, 3, 205, False, "sofia", COMPLETED, None, "major"),
    (-2, "Fix leaking tap", "Delgado Home", "plumbing", "41 Spruce St", "78705", 13, 2, 40, False, "kofi", ASSIGNED + ["ongoing", "incomplete:Wrong part, customer to reorder"], None, "minor"),
    (-1, "Replace damaged shingles", "Riverside Duplex", "roofing", "77 River Rd", "78741", 8, 3, 150, False, "ben", COMPLETED, None, "major"),
    (0, "Install 6-panel solar array", "Greenfield School", "other", "1 Greenfield Way", "78745", 8, 4, 270, False, "ben", ONGOING, SOLAR, "major"),
    (0, "Lockout, front door", "Walker Residence", "locksmith", "63 Walker St", "78704", 0, 0, 25, True, "lena", ASSIGNED, None, "major"),
    (0, "Burst pipe under sink", "Corner Deli", "plumbing", "12 Corner St", "78701", 0, 0, 85, True, None, UNASSIGNED, None, "major"),
    (0, "Fix wobbly fence gate", "Ames Residence", "handyman", "27 Ames Ln", "78722", 11, 3, 50, False, "kofi", ASSIGNED, None, "major"),
    (0, "Pool pump not priming", "Lakeside HOA", "other", "400 Lakeside Dr", "78734", 13, 3, 90, False, "sofia", ASSIGNED, POOL, "major"),
    (1, "Replace outdoor light (small job)", "Nguyen Residence", "electrical", "9 Bell Ave", "78703", 14, 3, 35, False, None, UNASSIGNED, None, "minor"),
    (1, "Paint front door and trim", "Osei Residence", "painting", "15 Osei Ct", "78702", 9, 4, 150, False, "ravi", ASSIGNED, None, "major"),
    (2, "Clean 3-bedroom flat", "Parker Flats", "cleaning", "200 Parker St", "78701", 9, 3, 145, False, None, UNASSIGNED, None, "major"),
    (3, "Roof leak inspection", "Mill Creek Church", "roofing", "3 Mill Creek Rd", "78744", 9, 3, 75, False, None, UNASSIGNED, None, "major"),
    (3, "Monthly pool service", "Hillcrest Club", "other", "5 Hillcrest Dr", "78746", 10, 2, 60, False, None, UNASSIGNED, POOL, "major"),
    (3, "Water heater swap", "Brennan Residence", "plumbing", "58 Brennan St", "78703", 8, 3, 180, False, "kofi", ASSIGNED, None, "major"),
    (4, "Solar site survey", "Greenfield School", "other", "1 Greenfield Way", "78745", 9, 3, 95, False, None, UNASSIGNED, SOLAR, "major"),
    (4, "Re-key 12 office locks", "Capitol Tower", "locksmith", "1 Capitol Sq", "78701", 8, 4, 205, False, None, UNASSIGNED, None, "major"),
    (5, "Move a piano", "Ellis Residence", "movers", "30 Ellis Ave", "78704", 10, 3, 120, False, None, UNASSIGNED, None, "major"),
    (5, "Trim two oak trees", "Barton Hills HOA", "tree_service", "1700 Barton Hills Dr", "78704", 8, 4, 240, False, None, UNASSIGNED, None, "major"),
    (6, "Lawn and hedge tidy", "Westlake Homes", "landscaping", "820 Westlake Dr", "78746", 9, 4, 110, False, None, UNASSIGNED, None, "major"),
    (6, "Fix squeaky doors (several)", "Ivy House", "handyman", "6 Ivy Ln", "78702", 13, 3, 65, False, None, UNASSIGNED, None, "major"),
]  # fmt: skip

BULK_TITLES = [
    ("Service call", "hvac"), ("Wiring inspection", "electrical"), ("Appliance repair", "appliance"),
    ("Filter replacement", "hvac"), ("Fuse box check", "electrical"), ("Stove igniter", "appliance"),
]  # fmt: skip
BULK_STREETS = [
    "Oak St",
    "Elm St",
    "Pecan Ct",
    "Cedar Ln",
    "Birch Way",
    "Mesa Dr",
    "Lamar Blvd",
]


class Command(BaseCommand):
    help = "Create demo organizations, staff and jobs for trying out the dispatcher UI."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset", action="store_true", help="delete the demo organizations first"
        )
        parser.add_argument(
            "--bulk",
            type=int,
            default=0,
            metavar="N",
            help="also create N extra unassigned jobs",
        )
        parser.add_argument(
            "--force", action="store_true", help="run even when DEBUG is off"
        )

    def handle(self, *args, **options):
        if not settings.DEBUG and not options["force"]:
            raise CommandError(
                "seed_demo only runs with DEBUG on (use --force if you are sure)."
            )

        with override_settings(GEOCODER_CLASS="geocoding.fake.FakeGeocoder"):
            if options["reset"]:
                self._reset()
            elif Organization.objects.filter(name=ORG_NAME).exists():
                self.stdout.write(
                    "Demo data already exists. Use --reset to rebuild it."
                )
                self._print_logins()
                return
            org, users = self._create_organization()
            self._create_jobs(org, users)
            self._create_planning_jobs(org, users)
            self._create_week(org, users)
            if options["bulk"]:
                self._create_bulk(org, users, options["bulk"])
            self._create_other_organization()

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {Job.objects.filter(organization=org).count()} jobs."
            )
        )
        self._print_logins()

    # ---- building blocks ----------------------------------------------------
    def _reset(self):
        ids = list(
            Organization.objects.filter(
                name__in=[ORG_NAME, OTHER_ORG_NAME]
            ).values_list("pk", flat=True)
        )
        if not ids:
            return
        # History is append-only: its queryset refuses delete(), so wipe it at SQL level.
        # Development databases only; this is why the command refuses to run without DEBUG.
        JobStatusHistory.objects.filter(organization_id__in=ids)._raw_delete(
            using="default"
        )
        Job.objects.filter(organization_id__in=ids).delete()
        CustomUser.objects.filter(
            organization_id__in=ids
        ).delete()  # technician profiles cascade
        Organization.objects.filter(pk__in=ids).delete()
        self.stdout.write("Removed the previous demo data.")

    def _create_organization(self):
        org = Organization.objects.create(
            name=ORG_NAME, email="office@brightline.example", phone="512-555-0100",
            address="100 Congress Ave", postal_code="78701", lat=30.2655, lng=-97.7431,
            geocode_status="ok", location_label="100 Congress Ave, Austin, TX 78701",
            work_start=datetime.time(7), work_end=datetime.time(18),
            timezone="America/Chicago",
            max_jobs_per_tech_per_day=2,  # low on purpose: a plan then shows the limit at work
        )  # fmt: skip
        users = {}
        for name in CUSTOM_SKILLS:
            Skill.objects.get_or_create(organization=org, name=name)
        for email, name, role, skill_names in STAFF:
            user = CustomUser.objects.create_user(
                email=email,
                password=PASSWORD,
                full_name=name,
                role=role,
                organization=org,
            )
            users[email.split("@")[0]] = user
            if role == "technician":
                profile = Technician.objects.create(
                    user=user, organization=org, phone="512-555-0100",
                    shift_start=datetime.time(8), shift_end=datetime.time(17),
                )  # fmt: skip
                profile.skills.set(
                    Skill.objects.filter(name__in=skill_names).filter(
                        Q(organization__isnull=True) | Q(organization=org)
                    )
                )
        return org, users

    def _create_jobs(self, org, users):
        today = timezone.now().astimezone(CENTRAL).date()
        actor = users["dispatcher"]
        for (
            offset,
            title,
            customer,
            category,
            address,
            zip_code,
            hour,
            hours,
            urgent,
            tech,
            path,
            phone,
            notes,
        ) in JOBS:
            day = today + datetime.timedelta(days=offset)
            fields = {
                "title": title, "customer_name": customer, "customer_phone": phone,
                "description": notes, "category": category, "address": address,
                "postal_code": zip_code, "is_urgent": urgent, "scheduled_date": day,
                "estimated_duration_minutes": max(hours, 1) * 60,
            }  # fmt: skip
            if not urgent:
                start = datetime.datetime.combine(
                    day, datetime.time(hour), tzinfo=CENTRAL
                )
                fields.update(
                    slot_start=start, slot_end=start + datetime.timedelta(hours=hours)
                )
            job = svc.create_job(
                organization=org,
                actor=actor,
                skills=svc.default_skills_for(category),
                **fields,
            )
            self._walk(job, path, users, tech)

    def _create_planning_jobs(self, org, users):
        """Jobs with a priority, jobs that are free any time that day, and one that
        nobody has the skill for. All unassigned: run the planner to see them placed."""
        today = timezone.now().astimezone(CENTRAL).date()
        nobody, _ = Skill.objects.get_or_create(name=NOBODY_SKILL)
        for (
            offset, title, customer, category, address, zip_code, hour, hours,
            priority, anytime, skill_names,
        ) in PLANNING_JOBS:  # fmt: skip
            day = today + datetime.timedelta(days=offset)
            if anytime:
                start, end = svc.opening_window(org, day)
            else:
                start = datetime.datetime.combine(
                    day, datetime.time(hour), tzinfo=CENTRAL
                )
                end = start + datetime.timedelta(hours=hours)
            skills = [nobody] if skill_names else svc.default_skills_for(category)
            svc.create_job(
                organization=org, actor=users["dispatcher"], skills=skills,
                title=title, customer_name=customer, category=category, address=address,
                postal_code=zip_code, scheduled_date=day, slot_start=start, slot_end=end,
                slot_is_fixed=not anytime, priority=priority,
                estimated_duration_minutes=60 if anytime else hours * 60,
            )  # fmt: skip

    def _create_week(self, org, users):
        """EXTRA_JOBS: every trade, custom kinds of work, minor jobs, uneven durations."""
        today = timezone.now().astimezone(CENTRAL).date()
        for (
            offset, title, customer, category, address, zip_code, hour, hours, minutes,
            urgent, tech, path, custom, complexity,
        ) in EXTRA_JOBS:  # fmt: skip
            day = today + datetime.timedelta(days=offset)
            if custom:
                skills = [Skill.objects.get(organization=org, name=custom)]
            else:
                skills = svc.default_skills_for(category, complexity)
            fields = {
                "title": title, "customer_name": customer, "category": category,
                "address": address, "postal_code": zip_code, "is_urgent": urgent,
                "scheduled_date": day, "estimated_duration_minutes": minutes,
                "complexity": complexity,
            }  # fmt: skip
            if not urgent:
                start = datetime.datetime.combine(
                    day, datetime.time(hour), tzinfo=CENTRAL
                )
                fields.update(
                    slot_start=start, slot_end=start + datetime.timedelta(hours=hours)
                )
            job = svc.create_job(
                organization=org, actor=users["dispatcher"], skills=skills, **fields
            )
            self._walk(job, path, users, tech)

    def _walk(self, job, path, users, tech_key):
        for step in path:
            to, _, reason = step.partition(":")
            if to == "assigned":
                technician = Technician.objects.get(user=users[tech_key])
                job = svc.transition(
                    job, to, users["dispatcher"], technician=technician
                )
            elif to == "canceled":
                job = svc.cancel_job(job=job, actor=users["head"], reason=reason)
            elif to == "incomplete" and not reason.startswith("Not viable"):
                # An incomplete job says when it will be done (ADR-049).
                follow_up = timezone.now().astimezone(
                    CENTRAL
                ).date() + datetime.timedelta(days=1)
                job = svc.transition(
                    job, to, users["dispatcher"], reason, follow_up_date=follow_up
                )
            else:
                job = svc.transition(job, to, users["dispatcher"], reason)

    def _create_bulk(self, org, users, count):
        today = timezone.now().astimezone(CENTRAL).date()
        for i in range(count):
            title, category = BULK_TITLES[i % len(BULK_TITLES)]
            day = today + datetime.timedelta(days=i % 5)
            start = datetime.datetime.combine(
                day, datetime.time(8 + i % 8), tzinfo=CENTRAL
            )
            svc.create_job(
                organization=org, actor=users["dispatcher"], skills=svc.default_skills_for(category),
                title=f"{title} #{i + 1}", customer_name=f"Customer {i + 1}", category=category,
                address=f"{100 + i} {BULK_STREETS[i % len(BULK_STREETS)]}", postal_code=f"787{i % 40:02d}",
                scheduled_date=day, slot_start=start, slot_end=start + datetime.timedelta(hours=1),
            )  # fmt: skip

    def _create_other_organization(self):
        """A second tenant, so you can check by eye that its jobs never show up."""
        org = Organization.objects.create(name=OTHER_ORG_NAME)
        head = CustomUser.objects.create_user(
            email="head@other.example", password=PASSWORD, full_name="Olivia Stone",
            role="head_dispatcher", organization=org,
        )  # fmt: skip
        start = datetime.datetime.combine(
            timezone.now().astimezone(CENTRAL).date(), datetime.time(10), tzinfo=CENTRAL
        )
        svc.create_job(
            organization=org, actor=head, skills=svc.default_skills_for("hvac"),
            title="SECRET: other organization's job", customer_name="Nobody You Should See",
            category="hvac", address="1 Hidden Rd", postal_code="78701",
            scheduled_date=start.date(), slot_start=start, slot_end=start + datetime.timedelta(hours=1),
        )  # fmt: skip

    def _print_logins(self):
        self.stdout.write(f"\nSign in with password {PASSWORD}")
        for email, name, role, _ in STAFF:
            self.stdout.write(f"  {role:16s} {email:26s} {name}")
        self.stdout.write(
            "  other tenant     head@other.example         (should see none of the jobs above)"
        )
