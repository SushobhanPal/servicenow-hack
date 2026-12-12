from pathlib import Path
import sys

# Ensure backend/ is importable when executed as a standalone script
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.department import Department, DepartmentService, RoutingRule
from app.models.enums import ConcernCategory, UrgencyLevel

DEFAULT_DEPARTMENTS = [
    {
        "code": "ACADEMIC_WELFARE",
        "name": "Academic Welfare Department",
        "description": "Academic advising, exam/assignment extensions, attendance waivers, and progression support.",
        "eligibility_info": "All undergraduate and postgraduate students.",
        "estimated_waiting_time": "1-2 business days",
        "contact_email": "academic.welfare@university.example.edu",
        "services": [
            {
                "name": "Extenuating Circumstances & Assessment Extensions",
                "description": "Coursework extensions, deferred exams, and attendance waivers.",
                "eligibility_info": "All enrolled students.",
                "estimated_waiting_time": "1-2 business days",
            },
            {
                "name": "Academic Advising & Study Support",
                "description": "Course load adjustments, tutoring, and academic recovery plans.",
                "eligibility_info": "All enrolled students.",
                "estimated_waiting_time": "2-3 business days",
            },
        ],
    },
    {
        "code": "MENTAL_HEALTH",
        "name": "Mental Health & Counselling Department",
        "description": "Confidential emotional wellbeing support, stress management, and counselling intake.",
        "eligibility_info": "All currently enrolled full-time and part-time university students.",
        "estimated_waiting_time": "1-2 business days (immediate triage for emergencies)",
        "contact_email": "counselling@university.example.edu",
        "services": [
            {
                "name": "Wellbeing Intake & Short-Term Counselling",
                "description": "Confidential 1-to-1 intake with a qualified student counsellor.",
                "eligibility_info": "All enrolled students.",
                "estimated_waiting_time": "1-2 business days",
            },
            {
                "name": "Urgent Wellbeing Escalation",
                "description": "Priority human review for high-distress or time-sensitive wellbeing situations.",
                "eligibility_info": "All enrolled students.",
                "estimated_waiting_time": "Within 2 hours for emergencies",
            },
        ],
    },
    {
        "code": "FINANCIAL_AID",
        "name": "Financial Aid & Scholarship Department",
        "description": "Emergency bursaries, tuition payment plans, scholarships, and cost-of-living guidance.",
        "eligibility_info": "Enrolled students experiencing financial hardship or scholarship/fee questions.",
        "estimated_waiting_time": "2-3 business days",
        "contact_email": "financial.aid@university.example.edu",
        "services": [
            {
                "name": "Emergency Hardship Grant Assessment",
                "description": "Rapid financial review for rent, food, or urgent living expenses.",
                "eligibility_info": "Enrolled students facing unexpected financial hardship.",
                "estimated_waiting_time": "1-2 business days",
            },
            {
                "name": "Scholarship & Tuition Payment Plan Advising",
                "description": "Flexible installment scheduling, fee waivers, and scholarship guidance.",
                "eligibility_info": "All enrolled students.",
                "estimated_waiting_time": "2-3 business days",
            },
        ],
    },
    {
        "code": "GRIEVANCE_REDRESSAL",
        "name": "Grievance Redressal Department",
        "description": "Formal student complaints, grade/policy appeals, and fair dispute resolution.",
        "eligibility_info": "All enrolled students.",
        "estimated_waiting_time": "2-4 business days",
        "contact_email": "grievance@university.example.edu",
        "services": [
            {
                "name": "Formal Complaint & Appeal Intake",
                "description": "Impartial review of academic, administrative, or service grievances.",
                "eligibility_info": "All enrolled students.",
                "estimated_waiting_time": "2-4 business days",
            },
        ],
    },
    {
        "code": "HEALTH_MEDICAL",
        "name": "Health & Medical Support Department",
        "description": "Campus clinic care, medical certificates, urgent health triage, and hospital coordination.",
        "eligibility_info": "All enrolled students.",
        "estimated_waiting_time": "Same day (immediate for medical emergencies)",
        "contact_email": "health.medical@university.example.edu",
        "services": [
            {
                "name": "Campus Medical Triage & Clinic Support",
                "description": "Medical consultation, illness documentation, and emergency care coordination.",
                "eligibility_info": "All enrolled students.",
                "estimated_waiting_time": "Same day",
            },
        ],
    },
    {
        "code": "HOSTEL_ACCOMMODATION",
        "name": "Hostel & Accommodation Department",
        "description": "Campus housing, room allocations, roommate disputes, mess/facility issues, and emergency shelter.",
        "eligibility_info": "Residential and off-campus students seeking accommodation support.",
        "estimated_waiting_time": "1-2 business days",
        "contact_email": "hostel@university.example.edu",
        "services": [
            {
                "name": "Hostel Allocation & Urgent Housing Support",
                "description": "Room transfers, emergency accommodation, and residential welfare.",
                "eligibility_info": "All enrolled students.",
                "estimated_waiting_time": "1 business day (same day for urgent housing)",
            },
        ],
    },
    {
        "code": "CAREER_PLACEMENT",
        "name": "Career Development & Placement Department",
        "description": "Internships, campus placements, resume reviews, and career counselling.",
        "eligibility_info": "All enrolled students.",
        "estimated_waiting_time": "2-3 business days",
        "contact_email": "careers@university.example.edu",
        "services": [
            {
                "name": "Placement & Internship Advising",
                "description": "Support for placement eligibility, recruiter issues, and career readiness.",
                "eligibility_info": "All enrolled students.",
                "estimated_waiting_time": "2-3 business days",
            },
        ],
    },
    {
        "code": "WOMEN_GENDER_WELFARE",
        "name": "Women & Gender Welfare Department",
        "description": "Confidential support for gender-based safety, POSH/harassment concerns, and women's welfare.",
        "eligibility_info": "All students seeking gender-sensitive support or safety intervention.",
        "estimated_waiting_time": "Same day (immediate for safety emergencies)",
        "contact_email": "women.welfare@university.example.edu",
        "services": [
            {
                "name": "Confidential Safety & Gender Welfare Support",
                "description": "Immediate protective support, counselling coordination, and committee referral.",
                "eligibility_info": "All enrolled students.",
                "estimated_waiting_time": "Same day",
            },
        ],
    },
    {
        "code": "SPORTS_CULTURE",
        "name": "Sports, Culture & Student Engagement Department",
        "description": "Student clubs, sports teams, cultural events, travel grants, and activity leave.",
        "eligibility_info": "All enrolled students.",
        "estimated_waiting_time": "2-3 business days",
        "contact_email": "sports.culture@university.example.edu",
        "services": [
            {
                "name": "Sports & Cultural Participation Support",
                "description": "Event approvals, sports facilities, and student club coordination.",
                "eligibility_info": "All enrolled students.",
                "estimated_waiting_time": "2-3 business days",
            },
        ],
    },
    {
        "code": "INCLUSIVITY_SAFETY",
        "name": "Inclusivity, Safety & Social Welfare Department",
        "description": "Campus safety, anti-ragging, accessibility adjustments, disability support, and social inclusion.",
        "eligibility_info": "All university students.",
        "estimated_waiting_time": "1-2 business days (immediate for safety/ragging emergencies)",
        "contact_email": "inclusivity.safety@university.example.edu",
        "services": [
            {
                "name": "Campus Safety & Anti-Ragging Response",
                "description": "Urgent intervention for bullying, ragging, discrimination, or campus safety threats.",
                "eligibility_info": "All enrolled students.",
                "estimated_waiting_time": "Immediate / Same day",
            },
            {
                "name": "Accessibility & Learning Adjustments",
                "description": "Exam accommodations, assistive tools, and inclusive campus access.",
                "eligibility_info": "Students with disabilities or chronic health needs.",
                "estimated_waiting_time": "2-3 business days",
            },
        ],
    },
]

DEFAULT_ROUTING_RULES = [
    {
        "name": "High Urgency Mental Health Escalation",
        "concern_category": ConcernCategory.MENTAL_HEALTH,
        "min_urgency": UrgencyLevel.HIGH,
        "target_code": "MENTAL_HEALTH",
        "secondary_codes": ["INCLUSIVITY_SAFETY"],
        "priority": 10,
        "force_human_review": True,
        "escalate_to_urgency": UrgencyLevel.HIGH,
        "keywords": [],
    },
    {
        "name": "Standard Mental Health Routing",
        "concern_category": ConcernCategory.MENTAL_HEALTH,
        "min_urgency": UrgencyLevel.LOW,
        "target_code": "MENTAL_HEALTH",
        "secondary_codes": [],
        "priority": 50,
        "force_human_review": False,
        "escalate_to_urgency": None,
        "keywords": [],
    },
    {
        "name": "Standard Academic Welfare Routing",
        "concern_category": ConcernCategory.ACADEMIC_WELFARE,
        "min_urgency": UrgencyLevel.LOW,
        "target_code": "ACADEMIC_WELFARE",
        "secondary_codes": [],
        "priority": 50,
        "force_human_review": False,
        "escalate_to_urgency": None,
        "keywords": [],
    },
    {
        "name": "Standard Financial Aid Routing",
        "concern_category": ConcernCategory.FINANCIAL_AID,
        "min_urgency": UrgencyLevel.LOW,
        "target_code": "FINANCIAL_AID",
        "secondary_codes": [],
        "priority": 50,
        "force_human_review": False,
        "escalate_to_urgency": None,
        "keywords": [],
    },
    {
        "name": "Standard Grievance Redressal Routing",
        "concern_category": ConcernCategory.GRIEVANCE_REDRESSAL,
        "min_urgency": UrgencyLevel.LOW,
        "target_code": "GRIEVANCE_REDRESSAL",
        "secondary_codes": [],
        "priority": 50,
        "force_human_review": False,
        "escalate_to_urgency": None,
        "keywords": [],
    },
    {
        "name": "Standard Health & Medical Routing",
        "concern_category": ConcernCategory.HEALTH_MEDICAL,
        "min_urgency": UrgencyLevel.LOW,
        "target_code": "HEALTH_MEDICAL",
        "secondary_codes": [],
        "priority": 40,
        "force_human_review": False,
        "escalate_to_urgency": None,
        "keywords": [],
    },
    {
        "name": "Standard Hostel & Accommodation Routing",
        "concern_category": ConcernCategory.HOSTEL_ACCOMMODATION,
        "min_urgency": UrgencyLevel.LOW,
        "target_code": "HOSTEL_ACCOMMODATION",
        "secondary_codes": [],
        "priority": 50,
        "force_human_review": False,
        "escalate_to_urgency": None,
        "keywords": [],
    },
    {
        "name": "Standard Career & Placement Routing",
        "concern_category": ConcernCategory.CAREER_PLACEMENT,
        "min_urgency": UrgencyLevel.LOW,
        "target_code": "CAREER_PLACEMENT",
        "secondary_codes": [],
        "priority": 50,
        "force_human_review": False,
        "escalate_to_urgency": None,
        "keywords": [],
    },
    {
        "name": "Standard Women & Gender Welfare Routing",
        "concern_category": ConcernCategory.WOMEN_GENDER_WELFARE,
        "min_urgency": UrgencyLevel.LOW,
        "target_code": "WOMEN_GENDER_WELFARE",
        "secondary_codes": ["INCLUSIVITY_SAFETY"],
        "priority": 30,
        "force_human_review": True,
        "escalate_to_urgency": None,
        "keywords": [],
    },
    {
        "name": "Standard Sports & Culture Routing",
        "concern_category": ConcernCategory.SPORTS_CULTURE,
        "min_urgency": UrgencyLevel.LOW,
        "target_code": "SPORTS_CULTURE",
        "secondary_codes": [],
        "priority": 50,
        "force_human_review": False,
        "escalate_to_urgency": None,
        "keywords": [],
    },
    {
        "name": "Standard Inclusivity & Safety Routing",
        "concern_category": ConcernCategory.INCLUSIVITY_SAFETY,
        "min_urgency": UrgencyLevel.LOW,
        "target_code": "INCLUSIVITY_SAFETY",
        "secondary_codes": [],
        "priority": 40,
        "force_human_review": False,
        "escalate_to_urgency": None,
        "keywords": [],
    },
    {
        "name": "General Fallback Safety & Welfare Routing",
        "concern_category": ConcernCategory.OTHER,
        "min_urgency": UrgencyLevel.LOW,
        "target_code": "INCLUSIVITY_SAFETY",
        "secondary_codes": [],
        "priority": 90,
        "force_human_review": False,
        "escalate_to_urgency": None,
        "keywords": [],
    },
]


def seed_departments_and_rules(db: Session) -> dict[str, Department]:
    """Idempotently seed all 10 university departments, services, and routing rules."""
    dept_map: dict[str, Department] = {}

    for item in DEFAULT_DEPARTMENTS:
        dept = db.scalar(select(Department).where(Department.code == item["code"]))
        if not dept:
            dept = Department(
                code=item["code"],
                name=item["name"],
                description=item["description"],
                is_active=True,
                eligibility_info=item["eligibility_info"],
                estimated_waiting_time=item["estimated_waiting_time"],
                contact_email=item["contact_email"],
            )
            db.add(dept)
            db.flush()
        else:
            dept.name = item["name"]
            dept.description = item["description"]
            dept.is_active = True

        for svc_data in item["services"]:
            existing_svc = db.scalar(
                select(DepartmentService).where(
                    DepartmentService.department_id == dept.id,
                    DepartmentService.name == svc_data["name"],
                )
            )
            if not existing_svc:
                db.add(
                    DepartmentService(
                        department_id=dept.id,
                        name=svc_data["name"],
                        description=svc_data["description"],
                        eligibility_info=svc_data["eligibility_info"],
                        estimated_waiting_time=svc_data["estimated_waiting_time"],
                        is_active=True,
                    )
                )
        dept_map[dept.code] = dept

    db.flush()

    for rule_data in DEFAULT_ROUTING_RULES:
        existing_rule = db.scalar(
            select(RoutingRule).where(RoutingRule.name == rule_data["name"])
        )
        if not existing_rule:
            target_dept = dept_map[rule_data["target_code"]]
            db.add(
                RoutingRule(
                    name=rule_data["name"],
                    concern_category=rule_data["concern_category"],
                    min_urgency=rule_data["min_urgency"],
                    target_department_id=target_dept.id,
                    secondary_department_codes=rule_data["secondary_codes"],
                    priority=rule_data["priority"],
                    force_human_review=rule_data["force_human_review"],
                    escalate_to_urgency=rule_data["escalate_to_urgency"],
                    keywords=rule_data["keywords"],
                    is_active=True,
                )
            )

    db.commit()
    return dept_map


if __name__ == "__main__":
    with SessionLocal() as session:
        departments = seed_departments_and_rules(session)
        print(f"Seeded {len(departments)} departments and default routing rules.")
