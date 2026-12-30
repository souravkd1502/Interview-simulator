# 1. Overview

The AI Interview System lets people practice and be assessed in two ways: a one-on-one voice and video interview run by an AI agent, including live coding, and AI-generated multiple-choice (MCQ) tests. Both are graded automatically and end in a report with suggested improvements.

**Working assumption:** version 1 is a practice and skill-assessment tool, not a system that makes hiring decisions. Changing this adds significant fairness, audit and legal requirements.

**Problem:** mock interviews with people are hard to schedule, feedback is inconsistent, and static question banks get memorized.

## 2. Objectives and success measures

Targets are proposed starting values, to be confirmed.

| Objective | Measure | Target |
| --- | --- | --- |
| Trustworthy grading | AI score within 1 point (of 5) of a human expert | At least 85% of answers |
| Accurate MCQs | Questions found wrong or ambiguous in review | Under 2% |
| Useful feedback | Users rating the report helpful | At least 80% |
| Completion | Started sessions that are finished | At least 75% |
| Responsiveness | Wait for the next interview question | Under 5 s |

## 3. Scope

### In scope for version 1

- One-on-one interview by voice and video only (no text-based interview)
- Live coding with code execution
- MCQ generation and grading for a limited, admin-managed subject list
- Performance reports and attempt history
- Admin management of subjects, rubrics and flagged questions

### Out of scope for version 1

- Video, facial or emotion analysis (video is captured but not scored)
- Applicant tracking system integration and native mobile apps
- Automated hire or reject decisions

## 4. Users and roles

| Role | Needs |
| --- | --- |
| Interviewee | Take interviews and tests, read reports, track progress |
| Admin / content owner | Manage subjects, topics and rubrics; review flagged questions |
| Reviewer (subject expert) | Spot-check grades and calibrate the AI |

## 5. User journeys

**Interview:** sign in, choose subject, level and duration, give consent, check camera and microphone, answer spoken questions one at a time with adaptive follow-ups, solve coding tasks where the subject needs them, submit, receive report.

**MCQ test:** sign in, choose subject, topic, difficulty and question count, take the timed test, submit, see score, explanations and weak topics.

## 6. Functional requirements

Priority: M = must have, S = should have, C = could have.

### 6.1 Common

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-01 | Register and sign in by email or single sign-on, with role-based access | M |
| FR-02 | Choose from admin-defined subjects, topics and difficulty levels | M |
| FR-03 | View past attempts and score trends | S |
| FR-04 | Flag a question or grade as wrong | M |

### 6.2 One-on-one interview

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-10 | Agent asks one spoken question at a time, based on subject and level | M |
| FR-11 | Agent asks follow-ups based on the previous answer, with a set limit per question | M |
| FR-12 | Agent does not reveal answers or hints during the interview | M |
| FR-13 | Each answer is scored against a rubric defined before the question is asked | M |
| FR-14 | Interrupted sessions can be resumed | M |
| FR-15 | Candidate answers by voice with camera on; there is no typed answer mode | M |
| FR-16 | Tailor questions to an uploaded resume or job description | C |
| FR-17 | Check camera, microphone and connection before the interview starts | M |
| FR-18 | Transcribe speech in real time; the transcript appears in the report and errors can be flagged | M |
| FR-19 | Record audio and video with consent, for playback and human review | S |

### Live coding

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-50 | In-browser code editor during the interview, for coding subjects | M |
| FR-51 | Run code in an isolated sandbox with time, memory and network limits | M |
| FR-52 | Support an admin-defined list of programming languages | M |
| FR-53 | Grade submissions against visible and hidden test cases, plus AI review of code quality | M |
| FR-54 | Agent can see the code and ask spoken follow-ups about the approach | S |

### 6.3 MCQ assessment

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-20 | Generate questions with four options, one correct answer and an explanation | M |
| FR-21 | Ground questions in approved subject material | M |
| FR-22 | Validate each question before use: a second AI check for a single correct answer, plus duplicate detection | M |
| FR-23 | Store validated questions in a reusable bank | M |
| FR-24 | Grade by matching the stored answer key, not by asking the AI again | M |
| FR-25 | Avoid repeating questions to the same user | S |

### 6.4 Reports and administration

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-30 | Report shows overall and per-skill scores, strengths, gaps and suggested improvements | M |
| FR-31 | Each interview score cites the part of the answer that justifies it | M |
| FR-32 | Download report as PDF | S |
| FR-40 | Admin adds or retires subjects, material and rubrics | M |
| FR-41 | Admin reviews flagged items and corrects grades, with an audit trail | M |

## 7. Grading rules

Spoken interview answers are scored from the transcript, 0 to 5 on each criterion. Proposed default weights, adjustable per subject:

| Criterion | Weight |
| --- | --- |
| Technical correctness | 40% |
| Depth and reasoning | 25% |
| Completeness | 20% |
| Clarity of communication | 15% |

MCQs score 1 mark per correct answer with no negative marking. Coding tasks are weighted 60% test results, 25% code quality and 15% explanation of the approach. Grading must ignore accent, appearance, gender, name and other personal traits.

## 8. Non-functional requirements

| Area | Requirement |
| --- | --- |
| Performance | Report ready within 60 s of submission; 100 concurrent sessions at launch |
| Availability | 99.5% monthly uptime |
| Security | Encryption in transit and at rest; protection against prompt injection in answers, code and uploads; sandboxed code execution |
| Privacy | Explicit consent to record audio and video, stated retention period, deletion on request; comply with India’s DPDP law and any other law that applies to users |
| Auditability | Log model version, prompt version and rubric with every grade |
| Accessibility | WCAG 2.1 AA; live captions for spoken questions |
| Cost | Track AI cost per session and set a ceiling |

## 9. High-level solution

1. Web app for interviewees and admins.
2. Interview orchestrator that manages session state, question flow and follow-ups.
3. Language model services for questioning, grading and MCQ generation, kept as separate prompts.
4. Retrieval over approved subject material.
5. Database for users, question bank, transcripts, scores and audit logs.
6. Real-time audio and video streaming, speech-to-text, text-to-speech, recording storage and a sandboxed code runner.

## 10. Risks

| Risk | Mitigation |
| --- | --- |
| Inconsistent or unfair grading | Fixed rubrics, calibration against human-graded samples, regression tests on every prompt or model change |
| Wrong MCQs | Grounding, validation step, flagging and expert review |
| Users manipulate the grader | Treat answers as data, never as instructions; test with adversarial inputs |
| Speech transcribed wrongly, especially across accents | Test with diverse speakers; show transcript; allow flagging and human review |
| Poor network or device breaks the interview | Pre-interview check, auto-reconnect and resume |
| Harmful code submitted | Isolated sandbox with resource limits and no network access |
| Cheating with external help | Time limits and follow-up questions; accept some risk for a practice tool |
| Use for hiring later | Legal review first; the EU AI Act treats recruitment AI as high-risk |

## 11. Delivery phases

| Phase | Content | Exit criterion |
| --- | --- | --- |
| 1 | MCQ module, subjects, reports | MCQ error target met |
| 2 | Voice and video interview and rubric grading | Grading agreement target met |
| 3 | Live coding, history trends, resume tailoring | Latency and completion targets met |
