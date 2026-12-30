import argparse
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import RubricVersion, Subject, Topic, User

DEFAULT_SUBJECTS = (
    (
        "python",
        "Python",
        (
            ("fundamentals", "Fundamentals"),
            ("algorithms", "Algorithms"),
            ("web", "Web Development"),
        ),
    ),
    (
        "javascript",
        "JavaScript",
        (
            ("fundamentals", "Fundamentals"),
            ("algorithms", "Algorithms"),
            ("web", "Web Development"),
        ),
    ),
    (
        "system-design",
        "System Design",
        (
            ("architecture", "Architecture"),
            ("databases", "Databases"),
            ("distributed-systems", "Distributed Systems"),
        ),
    ),
)

INTERVIEW_RUBRIC = {
    "technical": {
        "name": "Technical correctness",
        "weight": 0.40,
        "scale": {"min": 0, "max": 5},
    },
    "reasoning": {
        "name": "Depth and reasoning",
        "weight": 0.25,
        "scale": {"min": 0, "max": 5},
    },
    "completeness": {
        "name": "Completeness",
        "weight": 0.20,
        "scale": {"min": 0, "max": 5},
    },
    "clarity": {
        "name": "Clarity of communication",
        "weight": 0.15,
        "scale": {"min": 0, "max": 5},
    },
}


def seed(database: Session, admin_email: str | None = None) -> None:
    for subject_code, subject_name, topics in DEFAULT_SUBJECTS:
        subject = database.execute(
            select(Subject).where(Subject.code == subject_code)
        ).scalar_one_or_none()
        if subject is None:
            subject = Subject(
                id=uuid.uuid4(), code=subject_code, name=subject_name, active=True
            )
            database.add(subject)
            database.flush()

        for topic_code, topic_name in topics:
            topic = database.execute(
                select(Topic).where(
                    Topic.subject_id == subject.id,
                    Topic.code == topic_code,
                )
            ).scalar_one_or_none()
            if topic is None:
                database.add(
                    Topic(
                        id=uuid.uuid4(),
                        subject_id=subject.id,
                        code=topic_code,
                        name=topic_name,
                        active=True,
                    )
                )

        rubric = database.execute(
            select(RubricVersion).where(
                RubricVersion.subject_id == subject.id,
                RubricVersion.name == "default-interview",
                RubricVersion.version == 1,
            )
        ).scalar_one_or_none()
        if rubric is None:
            database.add(
                RubricVersion(
                    id=uuid.uuid4(),
                    subject_id=subject.id,
                    name="default-interview",
                    version=1,
                    rubric_type="interview",
                    criteria=INTERVIEW_RUBRIC,
                    weights={
                        "technical": 0.40,
                        "reasoning": 0.25,
                        "completeness": 0.20,
                        "clarity": 0.15,
                    },
                    prompt_version="interview-grading-v1",
                    active=True,
                )
            )

    if admin_email:
        admin = database.execute(
            select(User).where(User.email == admin_email.lower())
        ).scalar_one_or_none()
        if admin is None:
            database.add(
                User(
                    id=uuid.uuid4(),
                    email=admin_email.lower(),
                    display_name="Administrator",
                    role="admin",
                    status="active",
                )
            )

    database.commit()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed the Interview Simulator database"
    )
    parser.add_argument("--admin-email", help="Optional initial administrator email")
    args = parser.parse_args()
    if SessionLocal is None:
        raise RuntimeError("Set DATABASE_URL before running the seed script")
    with SessionLocal() as database:
        seed(database, args.admin_email)


if __name__ == "__main__":
    main()
