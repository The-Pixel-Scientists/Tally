-- Warehouse snapshot
-- Tenant: 00000000-0000-4000-8000-000000000001
-- Created: 2026-12-01T10:30:00.000Z
-- Model version: 10

SET client_encoding = 'UTF8';
BEGIN;

CREATE TABLE "dim_organisation" (
  "organisation_sk" bigint NOT NULL,
  "organisation_id" uuid NOT NULL,
  "status" text,
  "name" text,
  "legal_form" text,
  "website" text,
  "org_id" text,
  "org_id_verified" boolean,
  "created_at" timestamptz,
  "identifier_gb_chc" text,
  "identifier_gb_sc" text,
  "identifier_gb_nic" text,
  "identifier_gb_coh" text,
  "identifier_gb_mpr" text,
  "identifier_xi_ror" text,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("organisation_sk")
);

CREATE TABLE "brg_organisation_identifier" (
  "organisation_identifier_sk" bigint NOT NULL,
  "organisation_identifier_id" uuid NOT NULL,
  "organisation_id" uuid,
  "organisation_sk" bigint,
  "scheme" text,
  "identifier" text,
  "verified" boolean,
  "verified_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("organisation_identifier_sk")
);

CREATE TABLE "brg_organisation_field" (
  "organisation_field_sk" bigint NOT NULL,
  "organisation_field_id" text NOT NULL,
  "organisation_id" uuid,
  "organisation_sk" bigint,
  "field" text,
  "field_label" text,
  "field_type" text,
  "value" text,
  "value_label" text,
  "value_number" numeric,
  "value_minor" bigint,
  "currency" text,
  "value_date" date,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("organisation_field_sk")
);

CREATE TABLE "dim_person" (
  "person_sk" bigint NOT NULL,
  "person_id" uuid NOT NULL,
  "status" text,
  "created_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("person_sk")
);

CREATE TABLE "dim_programme" (
  "programme_sk" bigint NOT NULL,
  "programme_id" uuid NOT NULL,
  "source_module" text,
  "title" text,
  "summary" text,
  "status" text,
  "created_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("programme_sk")
);

CREATE TABLE "fct_commitment" (
  "commitment_sk" bigint NOT NULL,
  "commitment_id" uuid NOT NULL,
  "source_module" text,
  "programme_id" uuid,
  "programme_sk" bigint,
  "organisation_id" uuid,
  "organisation_sk" bigint,
  "amount_minor" bigint,
  "currency" text,
  "committed_on" date,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("commitment_sk")
);

CREATE TABLE "dim_date" (
  "date" date NOT NULL,
  "year" integer NOT NULL,
  "quarter" integer NOT NULL,
  "month" integer NOT NULL,
  "fiscal_year" integer NOT NULL,
  "fiscal_quarter" integer NOT NULL,
  PRIMARY KEY ("date")
);

CREATE TABLE "agg_commitment_month" (
  "id" text NOT NULL,
  "month" date NOT NULL,
  "programme_id" uuid NOT NULL,
  "currency" text NOT NULL,
  "awards" integer NOT NULL,
  "amount_minor" bigint NOT NULL,
  PRIMARY KEY ("id")
);

CREATE TABLE "dim_round" (
  "round_sk" bigint NOT NULL,
  "round_id" uuid NOT NULL,
  "programme_id" uuid,
  "programme_sk" bigint,
  "title" text,
  "opens_at" timestamptz,
  "closes_at" timestamptz,
  "budget_minor" bigint,
  "award_min_minor" bigint,
  "award_max_minor" bigint,
  "currency" text,
  "created_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("round_sk")
);

CREATE TABLE "fct_application" (
  "application_sk" bigint NOT NULL,
  "application_id" uuid NOT NULL,
  "round_id" uuid,
  "round_sk" bigint,
  "organisation_id" uuid,
  "organisation_sk" bigint,
  "applicant_person_id" uuid,
  "applicant_person_sk" bigint,
  "applicant_kind" text,
  "host_organisation_id" uuid,
  "host_organisation_sk" bigint,
  "status" text,
  "submitted_at" timestamptz,
  "submitted_late" boolean,
  "withdrawn_at" timestamptz,
  "outcome" text,
  "commitment_id" uuid,
  "created_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("application_sk")
);

CREATE TABLE "fct_score" (
  "score_sk" bigint NOT NULL,
  "score_id" uuid NOT NULL,
  "application_id" uuid,
  "round_id" uuid,
  "round_sk" bigint,
  "stage_id" uuid,
  "assignment_id" uuid,
  "criterion_id" uuid,
  "criterion" text,
  "weight" integer,
  "score" integer,
  "submitted_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("score_sk")
);

CREATE TABLE "brg_application_country" (
  "application_country_sk" bigint NOT NULL,
  "application_country_id" uuid NOT NULL,
  "application_id" uuid,
  "role" text,
  "country_code" text,
  "position" integer,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("application_country_sk")
);

CREATE TABLE "brg_application_field" (
  "application_field_sk" bigint NOT NULL,
  "application_field_id" text NOT NULL,
  "application_id" uuid,
  "field" text,
  "field_label" text,
  "field_type" text,
  "value" text,
  "value_label" text,
  "value_number" numeric,
  "value_minor" bigint,
  "currency" text,
  "value_date" date,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("application_field_sk")
);

CREATE TABLE "fct_budget_line" (
  "budget_line_sk" bigint NOT NULL,
  "budget_line_id" uuid NOT NULL,
  "application_id" uuid,
  "category" text,
  "year" integer,
  "quarter" integer,
  "planned_minor" bigint,
  "contracted_minor" bigint,
  "actual_minor" bigint,
  "position" integer,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("budget_line_sk")
);

CREATE TABLE "fct_instalment" (
  "instalment_sk" bigint NOT NULL,
  "instalment_id" uuid NOT NULL,
  "application_id" uuid,
  "commitment_id" uuid,
  "due_on" date,
  "amount_minor" bigint,
  "currency" text,
  "basis" text,
  "condition" text,
  "paid_on" date,
  "sent_at" timestamptz,
  "settled_on" date,
  "position" integer,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("instalment_sk")
);

CREATE TABLE "fct_agreement" (
  "agreement_sk" bigint NOT NULL,
  "agreement_id" uuid NOT NULL,
  "application_id" uuid,
  "state" text,
  "offered_at" timestamptz,
  "accepted_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("agreement_sk")
);

CREATE TABLE "fct_award_condition" (
  "award_condition_sk" bigint NOT NULL,
  "award_condition_id" uuid NOT NULL,
  "application_id" uuid,
  "title" text,
  "payment_id" uuid,
  "state" text,
  "decided_at" timestamptz,
  "position" integer,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("award_condition_sk")
);

CREATE TABLE "fct_variation" (
  "variation_sk" bigint NOT NULL,
  "variation_id" uuid NOT NULL,
  "application_id" uuid,
  "award_before_minor" bigint,
  "award_after_minor" bigint,
  "status" text,
  "created_at" timestamptz,
  "settled_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("variation_sk")
);

CREATE TABLE "fct_closeout" (
  "closeout_sk" bigint NOT NULL,
  "closeout_id" uuid NOT NULL,
  "application_id" uuid,
  "award_minor" bigint,
  "paid_minor" bigint,
  "released_minor" bigint,
  "underspend_minor" bigint,
  "closed_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("closeout_sk")
);

CREATE TABLE "dim_form" (
  "form_sk" bigint NOT NULL,
  "form_id" uuid NOT NULL,
  "title" text,
  "respondents" text,
  "opens_at" timestamptz,
  "closes_at" timestamptz,
  "archived_at" timestamptz,
  "created_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("form_sk")
);

CREATE TABLE "fct_form_response" (
  "form_response_sk" bigint NOT NULL,
  "form_response_id" uuid NOT NULL,
  "form_id" uuid,
  "form_sk" bigint,
  "form_version_id" uuid,
  "route" text,
  "respondent_person_id" uuid,
  "respondent_person_sk" bigint,
  "submitted_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("form_response_sk")
);

CREATE TABLE "fct_form_answer" (
  "form_answer_sk" bigint NOT NULL,
  "form_answer_id" text NOT NULL,
  "response_id" uuid,
  "form_id" uuid,
  "form_sk" bigint,
  "field_id" text,
  "question" text,
  "classification" text,
  "value" text,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("form_answer_sk")
);

CREATE TABLE "dim_framework" (
  "framework_sk" bigint NOT NULL,
  "framework_id" uuid NOT NULL,
  "name" text,
  "version" integer,
  "archived_at" timestamptz,
  "created_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("framework_sk")
);

CREATE TABLE "dim_outcome" (
  "outcome_sk" bigint NOT NULL,
  "outcome_id" uuid NOT NULL,
  "framework_id" uuid,
  "framework_sk" bigint,
  "name" text,
  "position" integer,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("outcome_sk")
);

CREATE TABLE "dim_indicator" (
  "indicator_sk" bigint NOT NULL,
  "indicator_id" uuid NOT NULL,
  "framework_id" uuid,
  "framework_sk" bigint,
  "outcome_id" uuid,
  "outcome_sk" bigint,
  "name" text,
  "unit" text,
  "unit_label" text,
  "direction" text,
  "aggregation" text,
  "position" integer,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("indicator_sk")
);

CREATE TABLE "fct_target" (
  "target_sk" bigint NOT NULL,
  "target_id" uuid NOT NULL,
  "framework_id" uuid,
  "framework_sk" bigint,
  "indicator_id" uuid,
  "indicator_sk" bigint,
  "programme_id" uuid,
  "programme_sk" bigint,
  "period_start" date,
  "period_end" date,
  "baseline" numeric,
  "target" numeric,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("target_sk")
);

CREATE TABLE "fct_result" (
  "result_sk" bigint NOT NULL,
  "result_id" uuid NOT NULL,
  "framework_id" uuid,
  "framework_sk" bigint,
  "indicator_id" uuid,
  "indicator_sk" bigint,
  "programme_id" uuid,
  "programme_sk" bigint,
  "application_id" uuid,
  "period_start" date,
  "period_end" date,
  "value" numeric,
  "source" text,
  "recorded_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("result_sk")
);

CREATE TABLE "fct_payment" (
  "payment_sk" bigint NOT NULL,
  "payment_id" uuid NOT NULL,
  "payee_party_id" uuid,
  "source_module" text,
  "source_kind" text,
  "source_id" uuid,
  "amount_minor" bigint,
  "currency" text,
  "due_on" date,
  "status" text,
  "requested_at" timestamptz,
  "paid_on" date,
  "cancelled_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("payment_sk")
);

CREATE TABLE "fct_payment_run" (
  "payment_run_sk" bigint NOT NULL,
  "payment_run_id" uuid NOT NULL,
  "status" text,
  "created_at" timestamptz,
  "submitted_at" timestamptz,
  "released_at" timestamptz,
  "paid_on" date,
  "cancelled_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("payment_run_sk")
);

CREATE TABLE "brg_payment_run_item" (
  "payment_run_item_sk" bigint NOT NULL,
  "payment_run_item_id" uuid NOT NULL,
  "run_id" uuid,
  "payment_id" uuid,
  "amount_minor" bigint,
  "currency" text,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("payment_run_item_sk")
);

CREATE TABLE "dim_board" (
  "board_sk" bigint NOT NULL,
  "board_id" uuid NOT NULL,
  "name" text,
  "kind" text,
  "parent_id" uuid,
  "quorum" integer,
  "archived_at" timestamptz,
  "created_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("board_sk")
);

CREATE TABLE "brg_seat" (
  "seat_sk" bigint NOT NULL,
  "seat_id" uuid NOT NULL,
  "board_id" uuid,
  "board_sk" bigint,
  "person_id" uuid,
  "person_sk" bigint,
  "role" text,
  "started_on" date,
  "ended_on" date,
  "term_ends_on" date,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("seat_sk")
);

CREATE TABLE "fct_meeting" (
  "meeting_sk" bigint NOT NULL,
  "meeting_id" uuid NOT NULL,
  "board_id" uuid,
  "board_sk" bigint,
  "title" text,
  "held_on" date,
  "status" text,
  "minutes_approved_at" timestamptz,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("meeting_sk")
);

CREATE TABLE "fct_attendance" (
  "attendance_sk" bigint NOT NULL,
  "attendance_id" uuid NOT NULL,
  "meeting_id" uuid,
  "board_id" uuid,
  "board_sk" bigint,
  "held_on" date,
  "person_id" uuid,
  "person_sk" bigint,
  "status" text,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("attendance_sk")
);

CREATE TABLE "fct_decision" (
  "decision_sk" bigint NOT NULL,
  "decision_id" uuid NOT NULL,
  "board_id" uuid,
  "board_sk" bigint,
  "meeting_id" uuid,
  "title" text,
  "outcome" text,
  "decided_on" date,
  "votes_for" integer,
  "votes_against" integer,
  "votes_abstained" integer,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("decision_sk")
);

CREATE TABLE "fct_vote" (
  "vote_sk" bigint NOT NULL,
  "vote_id" uuid NOT NULL,
  "decision_id" uuid,
  "board_id" uuid,
  "board_sk" bigint,
  "decided_on" date,
  "person_id" uuid,
  "person_sk" bigint,
  "choice" text,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("vote_sk")
);

CREATE TABLE "brg_decision_organisation" (
  "decision_organisation_sk" bigint NOT NULL,
  "decision_organisation_id" uuid NOT NULL,
  "decision_id" uuid,
  "organisation_id" uuid,
  "organisation_sk" bigint,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("decision_organisation_sk")
);

CREATE TABLE "dim_delegation_rule" (
  "delegation_rule_sk" bigint NOT NULL,
  "delegation_rule_id" uuid NOT NULL,
  "duty" text,
  "action" text,
  "ceiling_minor" bigint,
  "currency" text,
  "approvers" integer,
  "holder_kind" text,
  "holder_role" text,
  "holder_team_id" uuid,
  "holder_board_id" uuid,
  "holder_board_sk" bigint,
  "ends_on" date,
  "valid_from" timestamptz NOT NULL,
  "valid_to" timestamptz,
  "is_current" boolean NOT NULL,
  PRIMARY KEY ("delegation_rule_sk")
);

COPY "dim_organisation" ("organisation_sk", "organisation_id", "status", "name", "legal_form", "website", "org_id", "org_id_verified", "created_at", "identifier_gb_chc", "identifier_gb_sc", "identifier_gb_nic", "identifier_gb_coh", "identifier_gb_mpr", "identifier_xi_ror", "valid_from", "valid_to", "is_current") FROM stdin;
1	494b7d73-070f-4895-80c5-9ebebcaeaa0b	active	Tab\there Trust	registered_charity	https://example.org/0	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
2	51e519d1-7f39-4d4a-89c5-bbb9c232a132	active	Back\\slash Society	charitable_incorporated_organisation	\N	GB-CHC-1200001	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
3	32051833-e1a2-4b40-8a2f-7ea6d89ef060	active	Line one\nLine two CIC	company_limited_by_guarantee	\N	GB-CHC-1200002	t	2025-04-07T09:00:00.000Z	1200002	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
4	4bd69bc5-e598-4b76-8396-8d373542fbae	active	\\.	community_interest_company	https://example.org/3	GB-CHC-1200003	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
5	9e466fa0-8f90-40ce-8708-abc496839119	active	\\N	unincorporated_group	\N	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
6	d0fae1cf-6c0b-4437-8df1-1e83d6f8dd4c	active	O'Hara; DROP TABLE "dim_person"; --	registered_charity	\N	GB-CHC-1200005	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
7	647a1ac4-0c07-45e8-87d4-768b1473eb9d	active	=SUM(A1:A9)	charitable_incorporated_organisation	https://example.org/6	GB-CHC-1200006	t	2025-04-07T09:00:00.000Z	1200006	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
8	67762c58-4d43-406e-8802-30d0572c0956	active	Cymdeithas Tŷ Gwyn £5 €6 日本	company_limited_by_guarantee	\N	GB-CHC-1200007	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
9	a0e09a17-67cf-43c0-86a9-b858031587e7	active	  spaced  	community_interest_company	\N	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
10	ced64280-2dec-46e7-82a6-2ec0211be0c2	active	Carriage\rReturn	unincorporated_group	https://example.org/9	GB-CHC-1200009	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
11	6a52a139-5236-4172-8caa-a6c0537fe2b4	active	Made-up organisation 11	registered_charity	\N	GB-CHC-1200010	t	2025-04-07T09:00:00.000Z	1200010	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
12	c415cff8-13a9-4b1a-8ff2-60303533c9df	active	Made-up organisation 12	charitable_incorporated_organisation	\N	GB-CHC-1200011	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
13	73032af2-9a1b-4d59-83f7-400c573c0cfc	active	Made-up organisation 13	company_limited_by_guarantee	https://example.org/12	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	2026-06-15T12:00:00.000Z	f
100001	73032af2-9a1b-4d59-83f7-400c573c0cfc	active	Made-up organisation 13 (renamed)	company_limited_by_guarantee	https://example.org/12	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-06-15T12:00:00.000Z	\N	t
14	c6ee5d8a-b5f6-452e-8f36-0935157d22c1	active	Made-up organisation 14	community_interest_company	\N	GB-CHC-1200013	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	2026-06-15T12:00:00.000Z	f
100002	c6ee5d8a-b5f6-452e-8f36-0935157d22c1	active	Made-up organisation 14 (renamed)	community_interest_company	\N	GB-CHC-1200013	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-06-15T12:00:00.000Z	\N	t
15	967447f6-f454-41fc-8eea-466d06789ff0	active	Made-up organisation 15	unincorporated_group	\N	GB-CHC-1200014	t	2025-04-07T09:00:00.000Z	1200014	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
16	777b127e-8417-4aba-8a1c-87e7b97c7f21	active	Made-up organisation 16	registered_charity	https://example.org/15	GB-CHC-1200015	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
17	96427815-249d-453e-8786-53b252d633a3	active	Made-up organisation 17	charitable_incorporated_organisation	\N	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
18	1815fae4-63c1-4427-8808-5704d9a3ffc8	active	Made-up organisation 18	company_limited_by_guarantee	\N	GB-CHC-1200017	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
19	0fc9ae36-53b9-4f08-8b9d-a7c561c676cf	active	Made-up organisation 19	community_interest_company	https://example.org/18	GB-CHC-1200018	t	2025-04-07T09:00:00.000Z	1200018	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
20	d129e442-f5bd-401b-8bfc-69f819c2c607	active	Made-up organisation 20	unincorporated_group	\N	GB-CHC-1200019	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
21	19c2b005-9d67-4883-85db-1ab442ee811b	active	Made-up organisation 21	registered_charity	\N	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
22	6016a458-e02a-4307-886b-7d4707973c2f	active	Made-up organisation 22	charitable_incorporated_organisation	https://example.org/21	GB-CHC-1200021	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
23	d5ff84cf-9439-48e9-8d01-c3a54180bc50	active	Made-up organisation 23	company_limited_by_guarantee	\N	GB-CHC-1200022	t	2025-04-07T09:00:00.000Z	1200022	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
24	89c20918-9894-4144-8b3d-a09d41e4e6d5	active	Made-up organisation 24	community_interest_company	\N	GB-CHC-1200023	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
25	a34ea533-ba2c-455d-8064-365f2b6b3dfb	active	Made-up organisation 25	unincorporated_group	https://example.org/24	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
26	f1b240ba-5c9e-4b8d-8cc4-465156bbacb8	active	Made-up organisation 26	registered_charity	\N	GB-CHC-1200025	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
27	ef104a70-a6b7-4e4f-89a6-1c1e57d44d65	active	Made-up organisation 27	charitable_incorporated_organisation	\N	GB-CHC-1200026	t	2025-04-07T09:00:00.000Z	1200026	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
28	1f34ba0f-e139-4d74-8645-a6d1358446dd	active	Made-up organisation 28	company_limited_by_guarantee	https://example.org/27	GB-CHC-1200027	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
29	228270be-986d-4a53-8444-ecd7782edf99	active	Made-up organisation 29	community_interest_company	\N	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
30	4665081c-f8c2-4ba9-843e-dfeb9b39721e	active	Made-up organisation 30	unincorporated_group	\N	GB-CHC-1200029	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
31	b1186166-cf19-4909-865d-3b8b86cf288b	active	Made-up organisation 31	registered_charity	https://example.org/30	GB-CHC-1200030	t	2025-04-07T09:00:00.000Z	1200030	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
32	de28a5cf-30fa-438f-8344-c8fab24bfad7	active	Made-up organisation 32	charitable_incorporated_organisation	\N	GB-CHC-1200031	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
33	3ea8fdc3-e5dc-4eb1-82bf-37f6f6eebcfb	active	Made-up organisation 33	company_limited_by_guarantee	\N	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
34	2898f695-5f3a-4494-89b6-6916a66749f1	active	Made-up organisation 34	community_interest_company	https://example.org/33	GB-CHC-1200033	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
35	36aec31b-0460-4a68-863e-8ebdc6a0df10	active	Made-up organisation 35	unincorporated_group	\N	GB-CHC-1200034	t	2025-04-07T09:00:00.000Z	1200034	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
36	680b6307-e987-4d3b-8ca4-19edb157e197	active	Made-up organisation 36	registered_charity	\N	GB-CHC-1200035	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
37	e81043d8-831b-477f-8c87-e78bd97c8183	active	Made-up organisation 37	charitable_incorporated_organisation	https://example.org/36	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
38	b34ebf41-d10c-484a-89fb-75c40ee49b96	active	Made-up organisation 38	company_limited_by_guarantee	\N	GB-CHC-1200037	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
39	253fcd3e-e989-4acf-8b34-2c4c50fc6c80	active	Made-up organisation 39	community_interest_company	\N	GB-CHC-1200038	t	2025-04-07T09:00:00.000Z	1200038	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
40	2c6fe48c-c5f8-4214-87d7-20aad090f0a1	active	Made-up organisation 40	unincorporated_group	https://example.org/39	GB-CHC-1200039	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
41	6a3419e1-599d-4327-8695-0e481197ae44	active	Made-up organisation 41	registered_charity	\N	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
42	04852d9b-1f59-48a7-8b30-d701df624a94	active	Made-up organisation 42	charitable_incorporated_organisation	\N	GB-CHC-1200041	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
43	11b700b6-6e29-47c7-832a-8fe86c315e9a	active	Made-up organisation 43	company_limited_by_guarantee	https://example.org/42	GB-CHC-1200042	t	2025-04-07T09:00:00.000Z	1200042	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
44	9aef64a4-197b-42e1-8784-a4258df5c1cf	active	Made-up organisation 44	community_interest_company	\N	GB-CHC-1200043	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
45	58926212-91de-4e46-82d2-11c7b6aa24b9	active	Made-up organisation 45	unincorporated_group	\N	\N	\N	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
46	708927b3-9281-435b-8015-0bdb1eb3ed32	active	Made-up organisation 46	registered_charity	https://example.org/45	GB-CHC-1200045	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
47	e1baac83-0ef3-4b5c-8079-39f6b941e11a	active	Made-up organisation 47	charitable_incorporated_organisation	\N	GB-CHC-1200046	t	2025-04-07T09:00:00.000Z	1200046	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
48	4e75fe51-b2d4-49ce-83d6-dd2c0cec2ab1	archived	Made-up organisation 48	company_limited_by_guarantee	\N	GB-CHC-1200047	f	2025-04-07T09:00:00.000Z	\N	\N	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "brg_organisation_identifier" ("organisation_identifier_sk", "organisation_identifier_id", "organisation_id", "organisation_sk", "scheme", "identifier", "verified", "verified_at", "valid_from", "valid_to", "is_current") FROM stdin;
\.

COPY "brg_organisation_field" ("organisation_field_sk", "organisation_field_id", "organisation_id", "organisation_sk", "field", "field_label", "field_type", "value", "value_label", "value_number", "value_minor", "currency", "value_date", "valid_from", "valid_to", "is_current") FROM stdin;
\.

COPY "dim_person" ("person_sk", "person_id", "status", "created_at", "valid_from", "valid_to", "is_current") FROM stdin;
49	0f79f63b-7a7d-44f8-8865-9408a328e9a8	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
50	365ca038-bf5f-4000-87ba-0dfcd1c76dc8	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
51	5a3d4695-e0dd-4566-82bb-57e7bf595160	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
52	33f417e0-198a-43e1-84e5-85f2005f5f7d	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
53	6f4bfd34-61a6-47f7-8a61-db7f5932e56d	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
54	cd006a42-6013-421c-8426-401a2d7867b7	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
55	2332423c-3431-48a7-81e7-5a9ea0df7829	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
56	0250ed71-d0a1-4f9a-8af5-d4e5addb4fdc	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
57	be04d2ee-37d9-402a-8a75-d631c0b98a33	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
58	c28f8e1e-aa02-4347-8be6-65e1509827a0	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
59	538ba1aa-9b8f-4271-8d00-55be62cc16e7	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
60	84ccf898-bd75-4e85-8321-9c5f978baae2	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
61	63db5e9a-f29b-4d7b-8b3b-4e395c0c85e3	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
62	3788b393-5f70-4e05-812c-43f7c888c08d	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
63	5575ead8-fabc-4c48-8c23-fc1aba37055f	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
64	f18fcf56-f309-49e6-8009-3f737b989cb9	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
65	b4cdefb1-e967-41b2-8ca1-ef13533cc876	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
66	f0ef67dc-3138-48eb-8e3e-827ab1186fcb	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
67	789a2dd9-fe15-4090-818a-85b17127c10c	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
68	70ff1edd-9972-4bb7-8f8a-07ca291442ed	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
69	6dbd23e3-b348-4a59-8f60-d7c52e3e337a	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
70	b63ed629-222e-44fb-84c7-172ca211614f	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
71	7bfebc19-868a-499e-8ed6-2d886f486c0b	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
72	538a4c82-98b6-49ab-86a9-af11cb68da2e	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
73	b95dc08e-0448-48b3-8662-7d1ef1c93868	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
74	979b8dcf-b2ad-44ef-8aef-6b29d615a48b	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
75	18db6483-8e8e-4ec3-8d9f-d0787ebca871	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
76	fb6ae17b-6c87-47f7-80c3-a694423486a2	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
77	0e7c4ca0-d3d2-41f4-8727-a1135d9d2761	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
78	3cb82c24-1cb0-488e-85a0-525652cc0a99	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
79	e14e49bb-0383-4824-8865-3f6ef2681925	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
80	761e3646-848d-4f82-8685-90cb7c865f09	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
81	90938843-2ca5-42a7-806d-fef63add4b13	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
82	4dafb168-91e6-46bf-897a-b223f0950101	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
83	d36c70b7-95df-4834-8ce5-c71b3572b467	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
84	7e7c4dfc-78db-4c96-8206-bb190105db3d	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
85	213b0cd0-86da-4808-815a-2c97d544826f	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
86	f5d16b58-a17c-433b-84e2-71385e1cac89	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
87	3080eab1-aa21-48bc-83b3-5e06b75d9bb0	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
88	88c98768-4c87-4b7c-8725-611f020433c7	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
89	e893eda6-4600-4735-833f-3178a690ddb4	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
90	ab71bfa0-1600-4b00-8bab-6a189c4809b1	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
91	d02f2d30-2463-4ac6-8ea0-b14f391fd052	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
92	a703a587-9bcf-4899-8bdb-f47eba493dcb	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
93	e356544e-e55c-4a9e-8093-24c0f99e1839	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
94	6820fccd-80d8-4c94-8946-77dbd7d9457c	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
95	f5336c82-8952-4d22-86ad-3d992b29b17d	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
96	06236212-3357-411c-8340-c414c0dcd945	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
97	9c0b8127-f5ba-4236-860e-bb5f4beedc42	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
98	efd74c33-2b79-4e7a-88ab-cf4ddbca6fd3	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
99	f03eb009-e8e8-46b4-8291-a40c31ae6254	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
100	f386e42c-debb-4fa8-808e-5220fcb0f209	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
101	f53c6806-96a7-49c9-88de-20635a9804f9	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
102	4d302010-7a90-408b-8bde-e08cb6f96673	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
103	92c0d4b1-9503-4d7d-859e-2619a3c459bd	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
104	f8b05fa1-a25d-4cc7-8740-d89c96d6725f	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
105	fb91f1aa-9314-4be8-8b14-03a5e8fa0aec	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
106	9058f1cb-ad2a-47fa-819a-73cb36d51c42	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
107	8f2cf4f2-8c0b-4c72-82dd-b3149825f747	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
108	7720acc9-47c1-4cbf-8d77-2df0ef0ed14b	active	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "dim_programme" ("programme_sk", "programme_id", "source_module", "title", "summary", "status", "created_at", "valid_from", "valid_to", "is_current") FROM stdin;
109	4e37667d-a32f-4337-892c-95227a8efbf3	grants	Community spaces	Community spaces, made up.	open	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
110	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	grants	Small grants	Small grants, made up.	open	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
111	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	grants	Youth work	Youth work, made up.	open	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_commitment" ("commitment_sk", "commitment_id", "source_module", "programme_id", "programme_sk", "organisation_id", "organisation_sk", "amount_minor", "currency", "committed_on", "valid_from", "valid_to", "is_current") FROM stdin;
112	80983cd0-b1e4-4b22-8dc2-ef6ee2b8266f	grants	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	4bd69bc5-e598-4b76-8396-8d373542fbae	4	1340850	GBP	2025-12-05	2026-02-02T08:00:00.000Z	2026-06-15T12:00:00.000Z	f
100003	80983cd0-b1e4-4b22-8dc2-ef6ee2b8266f	grants	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	4bd69bc5-e598-4b76-8396-8d373542fbae	4	1340950	GBP	2025-12-05	2026-06-15T12:00:00.000Z	\N	t
113	68ec93c4-a5d1-4303-831c-84621c737485	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	d0fae1cf-6c0b-4437-8df1-1e83d6f8dd4c	6	1968350	GBP	2025-12-09	2026-02-02T08:00:00.000Z	\N	t
114	93240be7-97e4-4e2f-879c-d91f58792129	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	647a1ac4-0c07-45e8-87d4-768b1473eb9d	7	1102400	GBP	2025-12-11	2026-02-02T08:00:00.000Z	\N	t
115	785feb92-e7b3-4641-8199-bdb5406be858	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	ced64280-2dec-46e7-82a6-2ec0211be0c2	10	2733900	GBP	2025-12-17	2026-02-02T08:00:00.000Z	\N	t
116	b98675d6-5575-491a-8947-d531ab39d088	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	6a52a139-5236-4172-8caa-a6c0537fe2b4	11	1014550	GBP	2025-12-19	2026-02-02T08:00:00.000Z	\N	t
117	05b75b8c-49e7-43f4-8635-9fe184e0478e	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	c6ee5d8a-b5f6-452e-8f36-0935157d22c1	14	2721350	GBP	2025-12-25	2026-02-02T08:00:00.000Z	\N	t
118	ef41fed6-44b3-47e1-8438-538fdb4dd737	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	967447f6-f454-41fc-8eea-466d06789ff0	15	1516550	GBP	2025-12-27	2026-02-02T08:00:00.000Z	\N	t
119	7d6947fa-7236-4bc7-8dcf-789ebd93ed54	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	96427815-249d-453e-8786-53b252d633a3	17	2369950	GBP	2025-12-31	2026-02-02T08:00:00.000Z	\N	t
120	271f69f0-ca8e-47b2-8d13-9d3bf7591d0c	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	d5ff84cf-9439-48e9-8d01-c3a54180bc50	23	550200	GBP	2026-01-12	2026-02-02T08:00:00.000Z	\N	t
121	3b380761-6bca-4e09-8a80-dd3e72e2753a	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	a34ea533-ba2c-455d-8064-365f2b6b3dfb	25	813750	GBP	2026-01-16	2026-02-02T08:00:00.000Z	\N	t
122	e7f3284c-af23-4047-877c-80420983a030	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	36aec31b-0460-4a68-863e-8ebdc6a0df10	35	2759000	GBP	2026-02-05	2026-02-02T08:00:00.000Z	\N	t
123	790c96a5-265e-4b7d-851e-2d66048654f1	grants	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	680b6307-e987-4d3b-8ca4-19edb157e197	36	1340850	GBP	2026-02-07	2026-02-02T08:00:00.000Z	2026-06-15T12:00:00.000Z	f
100004	790c96a5-265e-4b7d-851e-2d66048654f1	grants	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	680b6307-e987-4d3b-8ca4-19edb157e197	36	1340950	GBP	2026-02-07	2026-06-15T12:00:00.000Z	\N	t
124	786570a6-cd20-4d50-81dc-416893a94483	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	b34ebf41-d10c-484a-89fb-75c40ee49b96	38	2206800	GBP	2026-02-11	2026-02-02T08:00:00.000Z	\N	t
125	81514a9d-b1c3-4756-87a1-37e58afbad68	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	253fcd3e-e989-4acf-8b34-2c4c50fc6c80	39	2646050	GBP	2026-02-13	2026-02-02T08:00:00.000Z	\N	t
126	e1b29ea1-e6f6-43dc-8402-7e97f4a8c0e5	grants	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	9aef64a4-197b-42e1-8784-a4258df5c1cf	44	763550	GBP	2026-02-23	2026-02-02T08:00:00.000Z	\N	t
127	24b4191b-9cb3-4968-8973-b69309a18e57	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	e1baac83-0ef3-4b5c-8079-39f6b941e11a	47	2909600	GBP	2026-03-01	2026-02-02T08:00:00.000Z	\N	t
128	0b8ba8bf-bca2-475a-8d71-25c3670f858d	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	32051833-e1a2-4b40-8a2f-7ea6d89ef060	3	2031100	GBP	2026-03-09	2026-02-02T08:00:00.000Z	\N	t
129	611edc6e-7d25-44e5-8b84-5e39c83ccb1b	grants	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	4bd69bc5-e598-4b76-8396-8d373542fbae	4	512550	GBP	2026-03-11	2026-02-02T08:00:00.000Z	\N	t
130	b8b15349-77a4-4cf8-8976-eec7b40b4f7a	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	d0fae1cf-6c0b-4437-8df1-1e83d6f8dd4c	6	2194250	GBP	2026-03-15	2026-02-02T08:00:00.000Z	\N	t
131	d53a033e-bf0b-4b44-84e1-dde80e0e3b0f	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	647a1ac4-0c07-45e8-87d4-768b1473eb9d	7	1403600	GBP	2026-03-17	2026-02-02T08:00:00.000Z	\N	t
132	9b4f198a-35bd-465a-88ff-e6beb3fd4217	grants	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	67762c58-4d43-406e-8802-30d0572c0956	8	2031100	GBP	2026-03-19	2026-02-02T08:00:00.000Z	\N	t
133	b2f1e494-512b-48fa-8f64-810a58ac5ae3	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	a0e09a17-67cf-43c0-86a9-b858031587e7	9	1729900	GBP	2026-03-21	2026-02-02T08:00:00.000Z	\N	t
134	e9d20bfb-c1fe-4eef-8152-531a500685be	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	6a52a139-5236-4172-8caa-a6c0537fe2b4	11	1152600	GBP	2026-03-25	2026-02-02T08:00:00.000Z	2026-06-15T12:00:00.000Z	f
100005	e9d20bfb-c1fe-4eef-8152-531a500685be	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	6a52a139-5236-4172-8caa-a6c0537fe2b4	11	1152700	GBP	2026-03-25	2026-06-15T12:00:00.000Z	\N	t
135	5fc456b1-3816-4668-8cd8-9183295a0aae	grants	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	c415cff8-13a9-4b1a-8ff2-60303533c9df	12	1253000	GBP	2026-03-27	2026-02-02T08:00:00.000Z	\N	t
136	b50463fe-a9f2-434b-88fa-780ea0a852fc	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	73032af2-9a1b-4d59-83f7-400c573c0cfc	13	2809200	GBP	2026-03-29	2026-02-02T08:00:00.000Z	\N	t
137	2155761a-6e85-43a2-8a83-deb7e495aa9f	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	96427815-249d-453e-8786-53b252d633a3	17	1767550	GBP	2026-04-06	2026-02-02T08:00:00.000Z	\N	t
138	b34c35ed-b921-4420-80cf-b5ccefed8eba	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	0fc9ae36-53b9-4f08-8b9d-a7c561c676cf	19	2784100	GBP	2026-04-10	2026-02-02T08:00:00.000Z	\N	t
139	af0ffc8f-fc8b-4237-8593-81df9be93ffc	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	6016a458-e02a-4307-886b-7d4707973c2f	22	575300	GBP	2026-04-16	2026-02-02T08:00:00.000Z	\N	t
140	8064641c-1085-48db-8435-acc3e62f2707	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	f1b240ba-5c9e-4b8d-8cc4-465156bbacb8	26	2282100	GBP	2026-04-24	2026-02-02T08:00:00.000Z	\N	t
141	cdd815d6-8a97-4e75-83f7-be9ccb01c2c9	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	4665081c-f8c2-4ba9-843e-dfeb9b39721e	30	1554200	GBP	2026-05-02	2026-02-02T08:00:00.000Z	\N	t
142	6949c4d8-ec89-42ef-8194-221350eac54d	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	b1186166-cf19-4909-865d-3b8b86cf288b	31	2369950	GBP	2026-05-04	2026-02-02T08:00:00.000Z	\N	t
143	5f33df77-975b-4a90-8678-87a328448bc4	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	3ea8fdc3-e5dc-4eb1-82bf-37f6f6eebcfb	33	2771550	GBP	2026-05-08	2026-02-02T08:00:00.000Z	\N	t
144	8ba16c24-a324-45fc-8a62-3b95f1d905e6	grants	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	680b6307-e987-4d3b-8ca4-19edb157e197	36	2871950	GBP	2026-05-14	2026-02-02T08:00:00.000Z	\N	t
145	6260550f-e799-493a-8172-80c49dc2b2b3	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	e81043d8-831b-477f-8c87-e78bd97c8183	37	889050	GBP	2026-05-16	2026-02-02T08:00:00.000Z	2026-06-15T12:00:00.000Z	f
100006	6260550f-e799-493a-8172-80c49dc2b2b3	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	e81043d8-831b-477f-8c87-e78bd97c8183	37	889150	GBP	2026-05-16	2026-06-15T12:00:00.000Z	\N	t
146	2b9b333f-f76b-4a6e-8b5e-f0eaa1e793a9	grants	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	2c6fe48c-c5f8-4214-87d7-20aad090f0a1	40	1353400	GBP	2026-05-22	2026-02-02T08:00:00.000Z	\N	t
147	921029ff-f5bd-4fb8-80a5-3f3e8ece9574	grants	4e37667d-a32f-4337-892c-95227a8efbf3	109	04852d9b-1f59-48a7-8b30-d701df624a94	42	2395050	GBP	2026-05-26	2026-02-02T08:00:00.000Z	\N	t
148	d3aae1ab-e9fa-4893-8fc1-386c54a163e5	grants	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	9aef64a4-197b-42e1-8784-a4258df5c1cf	44	2583300	GBP	2026-05-30	2026-02-02T08:00:00.000Z	\N	t
149	3be65251-1bcd-4629-8226-8a4d18c30f9d	grants	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	e1baac83-0ef3-4b5c-8079-39f6b941e11a	47	2395050	GBP	2026-06-05	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "dim_date" ("date", "year", "quarter", "month", "fiscal_year", "fiscal_quarter") FROM stdin;
2025-12-05	2025	4	12	2025	3
2025-12-06	2025	4	12	2025	3
2025-12-07	2025	4	12	2025	3
2025-12-08	2025	4	12	2025	3
2025-12-09	2025	4	12	2025	3
2025-12-10	2025	4	12	2025	3
2025-12-11	2025	4	12	2025	3
2025-12-12	2025	4	12	2025	3
2025-12-13	2025	4	12	2025	3
2025-12-14	2025	4	12	2025	3
2025-12-15	2025	4	12	2025	3
2025-12-16	2025	4	12	2025	3
2025-12-17	2025	4	12	2025	3
2025-12-18	2025	4	12	2025	3
2025-12-19	2025	4	12	2025	3
2025-12-20	2025	4	12	2025	3
2025-12-21	2025	4	12	2025	3
2025-12-22	2025	4	12	2025	3
2025-12-23	2025	4	12	2025	3
2025-12-24	2025	4	12	2025	3
2025-12-25	2025	4	12	2025	3
2025-12-26	2025	4	12	2025	3
2025-12-27	2025	4	12	2025	3
2025-12-28	2025	4	12	2025	3
2025-12-29	2025	4	12	2025	3
2025-12-30	2025	4	12	2025	3
2025-12-31	2025	4	12	2025	3
2026-01-01	2026	1	1	2025	4
2026-01-02	2026	1	1	2025	4
2026-01-03	2026	1	1	2025	4
2026-01-04	2026	1	1	2025	4
2026-01-05	2026	1	1	2025	4
2026-01-06	2026	1	1	2025	4
2026-01-07	2026	1	1	2025	4
2026-01-08	2026	1	1	2025	4
2026-01-09	2026	1	1	2025	4
2026-01-10	2026	1	1	2025	4
2026-01-11	2026	1	1	2025	4
2026-01-12	2026	1	1	2025	4
2026-01-13	2026	1	1	2025	4
2026-01-14	2026	1	1	2025	4
2026-01-15	2026	1	1	2025	4
2026-01-16	2026	1	1	2025	4
2026-01-17	2026	1	1	2025	4
2026-01-18	2026	1	1	2025	4
2026-01-19	2026	1	1	2025	4
2026-01-20	2026	1	1	2025	4
2026-01-21	2026	1	1	2025	4
2026-01-22	2026	1	1	2025	4
2026-01-23	2026	1	1	2025	4
2026-01-24	2026	1	1	2025	4
2026-01-25	2026	1	1	2025	4
2026-01-26	2026	1	1	2025	4
2026-01-27	2026	1	1	2025	4
2026-01-28	2026	1	1	2025	4
2026-01-29	2026	1	1	2025	4
2026-01-30	2026	1	1	2025	4
2026-01-31	2026	1	1	2025	4
2026-02-01	2026	1	2	2025	4
2026-02-02	2026	1	2	2025	4
2026-02-03	2026	1	2	2025	4
2026-02-04	2026	1	2	2025	4
2026-02-05	2026	1	2	2025	4
2026-02-06	2026	1	2	2025	4
2026-02-07	2026	1	2	2025	4
2026-02-08	2026	1	2	2025	4
2026-02-09	2026	1	2	2025	4
2026-02-10	2026	1	2	2025	4
2026-02-11	2026	1	2	2025	4
2026-02-12	2026	1	2	2025	4
2026-02-13	2026	1	2	2025	4
2026-02-14	2026	1	2	2025	4
2026-02-15	2026	1	2	2025	4
2026-02-16	2026	1	2	2025	4
2026-02-17	2026	1	2	2025	4
2026-02-18	2026	1	2	2025	4
2026-02-19	2026	1	2	2025	4
2026-02-20	2026	1	2	2025	4
2026-02-21	2026	1	2	2025	4
2026-02-22	2026	1	2	2025	4
2026-02-23	2026	1	2	2025	4
2026-02-24	2026	1	2	2025	4
2026-02-25	2026	1	2	2025	4
2026-02-26	2026	1	2	2025	4
2026-02-27	2026	1	2	2025	4
2026-02-28	2026	1	2	2025	4
2026-03-01	2026	1	3	2025	4
2026-03-02	2026	1	3	2025	4
2026-03-03	2026	1	3	2025	4
2026-03-04	2026	1	3	2025	4
2026-03-05	2026	1	3	2025	4
2026-03-06	2026	1	3	2025	4
2026-03-07	2026	1	3	2025	4
2026-03-08	2026	1	3	2025	4
2026-03-09	2026	1	3	2025	4
2026-03-10	2026	1	3	2025	4
2026-03-11	2026	1	3	2025	4
2026-03-12	2026	1	3	2025	4
2026-03-13	2026	1	3	2025	4
2026-03-14	2026	1	3	2025	4
2026-03-15	2026	1	3	2025	4
2026-03-16	2026	1	3	2025	4
2026-03-17	2026	1	3	2025	4
2026-03-18	2026	1	3	2025	4
2026-03-19	2026	1	3	2025	4
2026-03-20	2026	1	3	2025	4
2026-03-21	2026	1	3	2025	4
2026-03-22	2026	1	3	2025	4
2026-03-23	2026	1	3	2025	4
2026-03-24	2026	1	3	2025	4
2026-03-25	2026	1	3	2025	4
2026-03-26	2026	1	3	2025	4
2026-03-27	2026	1	3	2025	4
2026-03-28	2026	1	3	2025	4
2026-03-29	2026	1	3	2025	4
2026-03-30	2026	1	3	2025	4
2026-03-31	2026	1	3	2025	4
2026-04-01	2026	2	4	2026	1
2026-04-02	2026	2	4	2026	1
2026-04-03	2026	2	4	2026	1
2026-04-04	2026	2	4	2026	1
2026-04-05	2026	2	4	2026	1
2026-04-06	2026	2	4	2026	1
2026-04-07	2026	2	4	2026	1
2026-04-08	2026	2	4	2026	1
2026-04-09	2026	2	4	2026	1
2026-04-10	2026	2	4	2026	1
2026-04-11	2026	2	4	2026	1
2026-04-12	2026	2	4	2026	1
2026-04-13	2026	2	4	2026	1
2026-04-14	2026	2	4	2026	1
2026-04-15	2026	2	4	2026	1
2026-04-16	2026	2	4	2026	1
2026-04-17	2026	2	4	2026	1
2026-04-18	2026	2	4	2026	1
2026-04-19	2026	2	4	2026	1
2026-04-20	2026	2	4	2026	1
2026-04-21	2026	2	4	2026	1
2026-04-22	2026	2	4	2026	1
2026-04-23	2026	2	4	2026	1
2026-04-24	2026	2	4	2026	1
2026-04-25	2026	2	4	2026	1
2026-04-26	2026	2	4	2026	1
2026-04-27	2026	2	4	2026	1
2026-04-28	2026	2	4	2026	1
2026-04-29	2026	2	4	2026	1
2026-04-30	2026	2	4	2026	1
2026-05-01	2026	2	5	2026	1
2026-05-02	2026	2	5	2026	1
2026-05-03	2026	2	5	2026	1
2026-05-04	2026	2	5	2026	1
2026-05-05	2026	2	5	2026	1
2026-05-06	2026	2	5	2026	1
2026-05-07	2026	2	5	2026	1
2026-05-08	2026	2	5	2026	1
2026-05-09	2026	2	5	2026	1
2026-05-10	2026	2	5	2026	1
2026-05-11	2026	2	5	2026	1
2026-05-12	2026	2	5	2026	1
2026-05-13	2026	2	5	2026	1
2026-05-14	2026	2	5	2026	1
2026-05-15	2026	2	5	2026	1
2026-05-16	2026	2	5	2026	1
2026-05-17	2026	2	5	2026	1
2026-05-18	2026	2	5	2026	1
2026-05-19	2026	2	5	2026	1
2026-05-20	2026	2	5	2026	1
2026-05-21	2026	2	5	2026	1
2026-05-22	2026	2	5	2026	1
2026-05-23	2026	2	5	2026	1
2026-05-24	2026	2	5	2026	1
2026-05-25	2026	2	5	2026	1
2026-05-26	2026	2	5	2026	1
2026-05-27	2026	2	5	2026	1
2026-05-28	2026	2	5	2026	1
2026-05-29	2026	2	5	2026	1
2026-05-30	2026	2	5	2026	1
2026-05-31	2026	2	5	2026	1
2026-06-01	2026	2	6	2026	1
2026-06-02	2026	2	6	2026	1
2026-06-03	2026	2	6	2026	1
2026-06-04	2026	2	6	2026	1
2026-06-05	2026	2	6	2026	1
\.

COPY "agg_commitment_month" ("id", "month", "programme_id", "currency", "awards", "amount_minor") FROM stdin;
3b13ae89-a08b-4d9a-8e54-d1047fc01eb5:2025-12-01:GBP	2025-12-01	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	GBP	1	1340950
3b13ae89-a08b-4d9a-8e54-d1047fc01eb5:2026-02-01:GBP	2026-02-01	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	GBP	2	2104500
3b13ae89-a08b-4d9a-8e54-d1047fc01eb5:2026-03-01:GBP	2026-03-01	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	GBP	3	3796650
3b13ae89-a08b-4d9a-8e54-d1047fc01eb5:2026-05-01:GBP	2026-05-01	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	GBP	3	6808650
4e37667d-a32f-4337-892c-95227a8efbf3:2025-12-01:GBP	2025-12-01	4e37667d-a32f-4337-892c-95227a8efbf3	GBP	4	9793550
4e37667d-a32f-4337-892c-95227a8efbf3:2026-01-01:GBP	2026-01-01	4e37667d-a32f-4337-892c-95227a8efbf3	GBP	1	813750
4e37667d-a32f-4337-892c-95227a8efbf3:2026-02-01:GBP	2026-02-01	4e37667d-a32f-4337-892c-95227a8efbf3	GBP	1	2206800
4e37667d-a32f-4337-892c-95227a8efbf3:2026-03-01:GBP	2026-03-01	4e37667d-a32f-4337-892c-95227a8efbf3	GBP	3	6733350
4e37667d-a32f-4337-892c-95227a8efbf3:2026-04-01:GBP	2026-04-01	4e37667d-a32f-4337-892c-95227a8efbf3	GBP	3	4624950
4e37667d-a32f-4337-892c-95227a8efbf3:2026-05-01:GBP	2026-05-01	4e37667d-a32f-4337-892c-95227a8efbf3	GBP	4	7609950
a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b:2025-12-01:GBP	2025-12-01	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	GBP	3	3633500
a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b:2026-01-01:GBP	2026-01-01	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	GBP	1	550200
a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b:2026-02-01:GBP	2026-02-01	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	GBP	2	5405050
a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b:2026-03-01:GBP	2026-03-01	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	GBP	4	7497000
a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b:2026-04-01:GBP	2026-04-01	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	GBP	1	2784100
a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b:2026-05-01:GBP	2026-05-01	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	GBP	1	2369950
a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b:2026-06-01:GBP	2026-06-01	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	GBP	1	2395050
\.

COPY "dim_round" ("round_sk", "round_id", "programme_id", "programme_sk", "title", "opens_at", "closes_at", "budget_minor", "award_min_minor", "award_max_minor", "currency", "created_at", "valid_from", "valid_to", "is_current") FROM stdin;
150	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	4e37667d-a32f-4337-892c-95227a8efbf3	109	Spring 2025	2025-05-01T09:00:00.000Z	2025-07-31T17:00:00.000Z	50000000	100000	2500000	GBP	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
151	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	4e37667d-a32f-4337-892c-95227a8efbf3	109	Autumn 2025	2025-05-01T09:00:00.000Z	2025-07-31T17:00:00.000Z	50000001	100000	2500000	GBP	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
152	0063c4ec-d125-4c49-8a54-db41af962c2e	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	Small grants 2025	2025-05-01T09:00:00.000Z	2025-07-31T17:00:00.000Z	50000002	100000	2500000	GBP	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
153	e1056e3a-61da-4106-83d0-6be0011082f0	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	Youth 2026	2025-05-01T09:00:00.000Z	2025-07-31T17:00:00.000Z	50000003	100000	2500000	GBP	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_application" ("application_sk", "application_id", "round_id", "round_sk", "organisation_id", "organisation_sk", "applicant_person_id", "applicant_person_sk", "applicant_kind", "host_organisation_id", "host_organisation_sk", "status", "submitted_at", "submitted_late", "withdrawn_at", "outcome", "commitment_id", "created_at", "valid_from", "valid_to", "is_current") FROM stdin;
154	1a462bd6-6de6-4ff2-8da3-688bac5d499e	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	494b7d73-070f-4895-80c5-9ebebcaeaa0b	1	0f79f63b-7a7d-44f8-8865-9408a328e9a8	49	organisation	\N	\N	submitted	2025-08-01T00:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
155	98a08328-903f-43fa-836c-54e3491ee07b	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	51e519d1-7f39-4d4a-89c5-bbb9c232a132	2	365ca038-bf5f-4000-87ba-0dfcd1c76dc8	50	organisation	\N	\N	submitted	2025-08-01T06:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
156	98d15020-09a8-43c3-806f-74673b41c78a	0063c4ec-d125-4c49-8a54-db41af962c2e	152	32051833-e1a2-4b40-8a2f-7ea6d89ef060	3	5a3d4695-e0dd-4566-82bb-57e7bf595160	51	organisation	\N	\N	submitted	2025-08-01T12:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
157	85a44bdd-48fd-4bc5-8324-42e8842b745e	e1056e3a-61da-4106-83d0-6be0011082f0	153	4bd69bc5-e598-4b76-8396-8d373542fbae	4	33f417e0-198a-43e1-84e5-85f2005f5f7d	52	organisation	\N	\N	submitted	2025-08-01T18:00:00.000Z	f	\N	accepted	80983cd0-b1e4-4b22-8dc2-ef6ee2b8266f	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
158	cce9a20d-09cb-40e1-84ca-69f8a1afdfae	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	9e466fa0-8f90-40ce-8708-abc496839119	5	6f4bfd34-61a6-47f7-8a61-db7f5932e56d	53	organisation	\N	\N	submitted	2025-08-02T00:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
159	90fb0f18-ecfd-46c3-8551-578c1f6c98ff	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	d0fae1cf-6c0b-4437-8df1-1e83d6f8dd4c	6	cd006a42-6013-421c-8426-401a2d7867b7	54	organisation	\N	\N	submitted	2025-08-02T06:00:00.000Z	f	\N	accepted	68ec93c4-a5d1-4303-831c-84621c737485	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
160	50709d48-b35a-4b5a-87c6-abba25f67833	0063c4ec-d125-4c49-8a54-db41af962c2e	152	647a1ac4-0c07-45e8-87d4-768b1473eb9d	7	2332423c-3431-48a7-81e7-5a9ea0df7829	55	organisation	\N	\N	submitted	2025-08-02T12:00:00.000Z	f	\N	accepted	93240be7-97e4-4e2f-879c-d91f58792129	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
161	cb92e877-8080-4550-8042-edb0342917df	e1056e3a-61da-4106-83d0-6be0011082f0	153	67762c58-4d43-406e-8802-30d0572c0956	8	0250ed71-d0a1-4f9a-8af5-d4e5addb4fdc	56	organisation	\N	\N	submitted	2025-08-02T18:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
162	10b41c9a-7d02-49d1-8547-acfde6813753	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	a0e09a17-67cf-43c0-86a9-b858031587e7	9	be04d2ee-37d9-402a-8a75-d631c0b98a33	57	organisation	\N	\N	submitted	2025-08-03T00:00:00.000Z	t	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
163	09fb6144-8d35-4a8d-870b-3ce382d26097	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	ced64280-2dec-46e7-82a6-2ec0211be0c2	10	c28f8e1e-aa02-4347-8be6-65e1509827a0	58	organisation	\N	\N	submitted	2025-08-03T06:00:00.000Z	f	\N	accepted	785feb92-e7b3-4641-8199-bdb5406be858	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
164	c1b14c3b-5fe8-454f-8499-f83d1d6e1a2f	0063c4ec-d125-4c49-8a54-db41af962c2e	152	6a52a139-5236-4172-8caa-a6c0537fe2b4	11	538ba1aa-9b8f-4271-8d00-55be62cc16e7	59	organisation	\N	\N	submitted	2025-08-03T12:00:00.000Z	f	\N	accepted	b98675d6-5575-491a-8947-d531ab39d088	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
165	4aa9f54a-33d2-4614-8a9b-f91b73bb09b9	e1056e3a-61da-4106-83d0-6be0011082f0	153	c415cff8-13a9-4b1a-8ff2-60303533c9df	12	84ccf898-bd75-4e85-8321-9c5f978baae2	60	organisation	\N	\N	submitted	2025-08-03T18:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
166	3640c20b-e5b5-4f60-8a37-dcfb65ec1a0e	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	73032af2-9a1b-4d59-83f7-400c573c0cfc	13	63db5e9a-f29b-4d7b-8b3b-4e395c0c85e3	61	organisation	\N	\N	submitted	2025-08-04T00:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
167	322f62e1-6f71-41d6-89fd-98f9e481d90e	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	c6ee5d8a-b5f6-452e-8f36-0935157d22c1	14	3788b393-5f70-4e05-812c-43f7c888c08d	62	organisation	\N	\N	submitted	2025-08-04T06:00:00.000Z	f	\N	accepted	05b75b8c-49e7-43f4-8635-9fe184e0478e	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
168	223943be-c1da-40ca-8ecf-0d1a2bf74181	0063c4ec-d125-4c49-8a54-db41af962c2e	152	967447f6-f454-41fc-8eea-466d06789ff0	15	5575ead8-fabc-4c48-8c23-fc1aba37055f	63	organisation	\N	\N	submitted	2025-08-04T12:00:00.000Z	f	\N	accepted	ef41fed6-44b3-47e1-8438-538fdb4dd737	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
169	d3a7770c-b4f4-4f70-8ac0-c5a3e06a4d54	e1056e3a-61da-4106-83d0-6be0011082f0	153	777b127e-8417-4aba-8a1c-87e7b97c7f21	16	f18fcf56-f309-49e6-8009-3f737b989cb9	64	organisation	\N	\N	withdrawn	2025-08-04T18:00:00.000Z	f	2025-08-07T18:00:00.000Z	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
170	59982217-332d-482d-8939-daf4c8980b01	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	96427815-249d-453e-8786-53b252d633a3	17	b4cdefb1-e967-41b2-8ca1-ef13533cc876	65	organisation	\N	\N	submitted	2025-08-05T00:00:00.000Z	f	\N	accepted	7d6947fa-7236-4bc7-8dcf-789ebd93ed54	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
171	865ee340-38ee-4477-8c25-cfd6f40047cf	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	1815fae4-63c1-4427-8808-5704d9a3ffc8	18	f0ef67dc-3138-48eb-8e3e-827ab1186fcb	66	organisation	\N	\N	submitted	2025-08-05T06:00:00.000Z	t	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
172	2a8d92b4-78c5-4eb4-8212-b9a30471ba93	0063c4ec-d125-4c49-8a54-db41af962c2e	152	0fc9ae36-53b9-4f08-8b9d-a7c561c676cf	19	789a2dd9-fe15-4090-818a-85b17127c10c	67	organisation	\N	\N	submitted	2025-08-05T12:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
173	0bf6b633-f595-408b-8207-7595233f74b4	e1056e3a-61da-4106-83d0-6be0011082f0	153	d129e442-f5bd-401b-8bfc-69f819c2c607	20	70ff1edd-9972-4bb7-8f8a-07ca291442ed	68	organisation	\N	\N	submitted	2025-08-05T18:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
174	f26eb658-741b-4128-8c9c-88f0091d3e31	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	19c2b005-9d67-4883-85db-1ab442ee811b	21	6dbd23e3-b348-4a59-8f60-d7c52e3e337a	69	organisation	\N	\N	submitted	2025-08-06T00:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
175	0dba2862-b441-4556-8f56-6d6d080865bf	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	6016a458-e02a-4307-886b-7d4707973c2f	22	b63ed629-222e-44fb-84c7-172ca211614f	70	organisation	\N	\N	submitted	2025-08-06T06:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
176	cd8e209e-7d1c-4bc3-85c3-8a966a8efe58	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d5ff84cf-9439-48e9-8d01-c3a54180bc50	23	7bfebc19-868a-499e-8ed6-2d886f486c0b	71	organisation	\N	\N	submitted	2025-08-06T12:00:00.000Z	f	\N	accepted	271f69f0-ca8e-47b2-8d13-9d3bf7591d0c	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
177	49836da0-fbee-48c5-89da-d9b20792452d	e1056e3a-61da-4106-83d0-6be0011082f0	153	\N	\N	538a4c82-98b6-49ab-86a9-af11cb68da2e	72	individual	51e519d1-7f39-4d4a-89c5-bbb9c232a132	2	submitted	2025-08-06T18:00:00.000Z	f	\N	accepted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
178	392f06e1-a593-484d-8aec-f1b0c87b91ca	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	a34ea533-ba2c-455d-8064-365f2b6b3dfb	25	b95dc08e-0448-48b3-8662-7d1ef1c93868	73	organisation	\N	\N	submitted	2025-08-07T00:00:00.000Z	f	\N	accepted	3b380761-6bca-4e09-8a80-dd3e72e2753a	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
179	fd165c52-1a9a-48aa-82df-86629423ad98	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	f1b240ba-5c9e-4b8d-8cc4-465156bbacb8	26	979b8dcf-b2ad-44ef-8aef-6b29d615a48b	74	organisation	\N	\N	submitted	2025-08-07T06:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
180	eaeced77-96db-4069-8d74-df3623f39fb8	0063c4ec-d125-4c49-8a54-db41af962c2e	152	ef104a70-a6b7-4e4f-89a6-1c1e57d44d65	27	18db6483-8e8e-4ec3-8d9f-d0787ebca871	75	organisation	\N	\N	submitted	2025-08-07T12:00:00.000Z	t	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
181	a385e4a4-0c76-4536-80c1-ad4de1bdab80	e1056e3a-61da-4106-83d0-6be0011082f0	153	1f34ba0f-e139-4d74-8645-a6d1358446dd	28	fb6ae17b-6c87-47f7-80c3-a694423486a2	76	organisation	\N	\N	submitted	2025-08-07T18:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
182	4c7969ac-4379-475e-86e8-17b643f0c1ee	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	228270be-986d-4a53-8444-ecd7782edf99	29	0e7c4ca0-d3d2-41f4-8727-a1135d9d2761	77	organisation	\N	\N	submitted	2025-08-08T00:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
183	968d7184-6089-48aa-8501-0ca14d74a1cb	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	4665081c-f8c2-4ba9-843e-dfeb9b39721e	30	3cb82c24-1cb0-488e-85a0-525652cc0a99	78	organisation	\N	\N	submitted	2025-08-08T06:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
184	8000c7ee-fc12-426e-84b4-bcb2a06c19ec	0063c4ec-d125-4c49-8a54-db41af962c2e	152	b1186166-cf19-4909-865d-3b8b86cf288b	31	e14e49bb-0383-4824-8865-3f6ef2681925	79	organisation	\N	\N	submitted	2025-08-08T12:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
185	7ebe9d52-2195-4cc9-8f2e-3a0a1261c9b3	e1056e3a-61da-4106-83d0-6be0011082f0	153	de28a5cf-30fa-438f-8344-c8fab24bfad7	32	761e3646-848d-4f82-8685-90cb7c865f09	80	organisation	\N	\N	withdrawn	2025-08-08T18:00:00.000Z	f	2025-08-11T18:00:00.000Z	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
186	31a2f74f-f82d-4d19-846c-0415b12cffc7	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	3ea8fdc3-e5dc-4eb1-82bf-37f6f6eebcfb	33	90938843-2ca5-42a7-806d-fef63add4b13	81	organisation	\N	\N	submitted	2025-08-09T00:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
187	615f7a1b-b139-45c3-8f01-c58e61b1b358	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	2898f695-5f3a-4494-89b6-6916a66749f1	34	4dafb168-91e6-46bf-897a-b223f0950101	82	organisation	\N	\N	submitted	2025-08-09T06:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
188	ed9a36aa-a638-4f93-8c5a-5a381519cab6	0063c4ec-d125-4c49-8a54-db41af962c2e	152	36aec31b-0460-4a68-863e-8ebdc6a0df10	35	d36c70b7-95df-4834-8ce5-c71b3572b467	83	organisation	\N	\N	submitted	2025-08-09T12:00:00.000Z	f	\N	accepted	e7f3284c-af23-4047-877c-80420983a030	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
189	b0c66bca-2117-4341-8195-56fffbb324a1	e1056e3a-61da-4106-83d0-6be0011082f0	153	680b6307-e987-4d3b-8ca4-19edb157e197	36	7e7c4dfc-78db-4c96-8206-bb190105db3d	84	organisation	\N	\N	submitted	2025-08-09T18:00:00.000Z	t	\N	accepted	790c96a5-265e-4b7d-851e-2d66048654f1	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
190	00a75e82-c2ab-4915-8ea1-f36cf48e1c2e	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	e81043d8-831b-477f-8c87-e78bd97c8183	37	213b0cd0-86da-4808-815a-2c97d544826f	85	organisation	\N	\N	submitted	2025-08-10T00:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
191	9ab23cd0-d4a9-4b64-83c6-432c39a7c059	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	b34ebf41-d10c-484a-89fb-75c40ee49b96	38	f5d16b58-a17c-433b-84e2-71385e1cac89	86	organisation	\N	\N	submitted	2025-08-10T06:00:00.000Z	f	\N	accepted	786570a6-cd20-4d50-81dc-416893a94483	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
192	1f01767f-055e-430c-8527-5f8c0f9bec0d	0063c4ec-d125-4c49-8a54-db41af962c2e	152	253fcd3e-e989-4acf-8b34-2c4c50fc6c80	39	3080eab1-aa21-48bc-83b3-5e06b75d9bb0	87	organisation	\N	\N	submitted	2025-08-10T12:00:00.000Z	f	\N	accepted	81514a9d-b1c3-4756-87a1-37e58afbad68	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
193	b3acec70-4db5-437b-8713-da38c33fb3b2	e1056e3a-61da-4106-83d0-6be0011082f0	153	2c6fe48c-c5f8-4214-87d7-20aad090f0a1	40	88c98768-4c87-4b7c-8725-611f020433c7	88	organisation	\N	\N	submitted	2025-08-10T18:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
194	7e9a6c28-38b9-44d0-84d8-283815ca02f0	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	6a3419e1-599d-4327-8695-0e481197ae44	41	e893eda6-4600-4735-833f-3178a690ddb4	89	organisation	\N	\N	submitted	2025-08-11T00:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
195	7bc40dc6-111d-4f80-845b-7df46c3e3149	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	04852d9b-1f59-48a7-8b30-d701df624a94	42	ab71bfa0-1600-4b00-8bab-6a189c4809b1	90	organisation	\N	\N	submitted	2025-08-11T06:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
196	8559704b-684b-4257-8158-2338e28c1322	0063c4ec-d125-4c49-8a54-db41af962c2e	152	11b700b6-6e29-47c7-832a-8fe86c315e9a	43	d02f2d30-2463-4ac6-8ea0-b14f391fd052	91	organisation	\N	\N	submitted	2025-08-11T12:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
197	ba81a022-39b7-43ac-89a9-57c69507dde6	e1056e3a-61da-4106-83d0-6be0011082f0	153	9aef64a4-197b-42e1-8784-a4258df5c1cf	44	a703a587-9bcf-4899-8bdb-f47eba493dcb	92	organisation	\N	\N	submitted	2025-08-11T18:00:00.000Z	f	\N	accepted	e1b29ea1-e6f6-43dc-8402-7e97f4a8c0e5	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
198	50d14a5d-6f91-40e3-8aa6-d4c3ecd6a9f0	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	58926212-91de-4e46-82d2-11c7b6aa24b9	45	e356544e-e55c-4a9e-8093-24c0f99e1839	93	organisation	\N	\N	submitted	2025-08-12T00:00:00.000Z	t	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
199	c2efa287-2bbc-4a40-8a05-3dd962f34ecc	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	708927b3-9281-435b-8015-0bdb1eb3ed32	46	6820fccd-80d8-4c94-8946-77dbd7d9457c	94	organisation	\N	\N	submitted	2025-08-12T06:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
200	e9df79b7-c4e9-420a-8ea3-649c68f9a45a	0063c4ec-d125-4c49-8a54-db41af962c2e	152	e1baac83-0ef3-4b5c-8079-39f6b941e11a	47	f5336c82-8952-4d22-86ad-3d992b29b17d	95	organisation	\N	\N	submitted	2025-08-12T12:00:00.000Z	f	\N	accepted	24b4191b-9cb3-4968-8973-b69309a18e57	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
201	d76ac6c5-8cc9-44ae-86f1-4dc3650a45c5	e1056e3a-61da-4106-83d0-6be0011082f0	153	\N	\N	06236212-3357-411c-8340-c414c0dcd945	96	individual	51e519d1-7f39-4d4a-89c5-bbb9c232a132	2	withdrawn	2025-08-12T18:00:00.000Z	f	2025-08-15T18:00:00.000Z	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
202	1637fe15-bc17-416d-83de-87bbecbca8af	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	494b7d73-070f-4895-80c5-9ebebcaeaa0b	1	9c0b8127-f5ba-4236-860e-bb5f4beedc42	97	organisation	\N	\N	submitted	2025-08-13T00:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
203	e2f7dd70-d395-4191-8299-03fac5162edd	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	51e519d1-7f39-4d4a-89c5-bbb9c232a132	2	efd74c33-2b79-4e7a-88ab-cf4ddbca6fd3	98	organisation	\N	\N	submitted	2025-08-13T06:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
204	b4d99409-c027-429b-84c0-d6e558f8ceaa	0063c4ec-d125-4c49-8a54-db41af962c2e	152	32051833-e1a2-4b40-8a2f-7ea6d89ef060	3	f03eb009-e8e8-46b4-8291-a40c31ae6254	99	organisation	\N	\N	submitted	2025-08-13T12:00:00.000Z	f	\N	accepted	0b8ba8bf-bca2-475a-8d71-25c3670f858d	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
205	fb248a9c-cd99-4b0d-8b9b-243954c73786	e1056e3a-61da-4106-83d0-6be0011082f0	153	4bd69bc5-e598-4b76-8396-8d373542fbae	4	f386e42c-debb-4fa8-808e-5220fcb0f209	100	organisation	\N	\N	submitted	2025-08-13T18:00:00.000Z	f	\N	accepted	611edc6e-7d25-44e5-8b84-5e39c83ccb1b	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
206	a915c23c-5213-4112-8866-792b86849ce5	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	9e466fa0-8f90-40ce-8708-abc496839119	5	f53c6806-96a7-49c9-88de-20635a9804f9	101	organisation	\N	\N	submitted	2025-08-14T00:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
207	c4390087-d8b6-48b5-8323-83e6ce6f69af	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	d0fae1cf-6c0b-4437-8df1-1e83d6f8dd4c	6	4d302010-7a90-408b-8bde-e08cb6f96673	102	organisation	\N	\N	submitted	2025-08-14T06:00:00.000Z	t	\N	accepted	b8b15349-77a4-4cf8-8976-eec7b40b4f7a	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
208	0e5ad13e-066e-4ca8-8dc1-57ffa34125a0	0063c4ec-d125-4c49-8a54-db41af962c2e	152	647a1ac4-0c07-45e8-87d4-768b1473eb9d	7	92c0d4b1-9503-4d7d-859e-2619a3c459bd	103	organisation	\N	\N	submitted	2025-08-14T12:00:00.000Z	f	\N	accepted	d53a033e-bf0b-4b44-84e1-dde80e0e3b0f	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
209	af421d8e-fde1-4402-8b80-937eaeaa6289	e1056e3a-61da-4106-83d0-6be0011082f0	153	67762c58-4d43-406e-8802-30d0572c0956	8	f8b05fa1-a25d-4cc7-8740-d89c96d6725f	104	organisation	\N	\N	submitted	2025-08-14T18:00:00.000Z	f	\N	accepted	9b4f198a-35bd-465a-88ff-e6beb3fd4217	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
210	fdc601f2-1b5b-47a6-8145-db636a5cc3b3	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	a0e09a17-67cf-43c0-86a9-b858031587e7	9	fb91f1aa-9314-4be8-8b14-03a5e8fa0aec	105	organisation	\N	\N	submitted	2025-08-15T00:00:00.000Z	f	\N	accepted	b2f1e494-512b-48fa-8f64-810a58ac5ae3	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
211	9f36d168-2006-4d7b-8d8c-1aba0b16bab5	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	ced64280-2dec-46e7-82a6-2ec0211be0c2	10	9058f1cb-ad2a-47fa-819a-73cb36d51c42	106	organisation	\N	\N	submitted	2025-08-15T06:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
212	74b87fa8-49bd-4444-8727-37ec1d09315c	0063c4ec-d125-4c49-8a54-db41af962c2e	152	6a52a139-5236-4172-8caa-a6c0537fe2b4	11	8f2cf4f2-8c0b-4c72-82dd-b3149825f747	107	organisation	\N	\N	submitted	2025-08-15T12:00:00.000Z	f	\N	accepted	e9d20bfb-c1fe-4eef-8152-531a500685be	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
213	3b5122ed-afe4-44f3-8561-0cf51d4822ca	e1056e3a-61da-4106-83d0-6be0011082f0	153	c415cff8-13a9-4b1a-8ff2-60303533c9df	12	7720acc9-47c1-4cbf-8d77-2df0ef0ed14b	108	organisation	\N	\N	submitted	2025-08-15T18:00:00.000Z	f	\N	accepted	5fc456b1-3816-4668-8cd8-9183295a0aae	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
214	4000be00-1cba-4092-866d-1bf395598c2b	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	73032af2-9a1b-4d59-83f7-400c573c0cfc	13	0f79f63b-7a7d-44f8-8865-9408a328e9a8	49	organisation	\N	\N	submitted	2025-08-16T00:00:00.000Z	f	\N	accepted	b50463fe-a9f2-434b-88fa-780ea0a852fc	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
215	17ff23a1-d05b-43e5-86c8-7c0d92e65057	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	c6ee5d8a-b5f6-452e-8f36-0935157d22c1	14	365ca038-bf5f-4000-87ba-0dfcd1c76dc8	50	organisation	\N	\N	submitted	2025-08-16T06:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
216	a611e395-7c07-4b95-8745-ae0217229acd	0063c4ec-d125-4c49-8a54-db41af962c2e	152	967447f6-f454-41fc-8eea-466d06789ff0	15	5a3d4695-e0dd-4566-82bb-57e7bf595160	51	organisation	\N	\N	submitted	2025-08-16T12:00:00.000Z	t	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
217	61ef7f83-8db9-4271-8f43-a8bb5490ecf5	e1056e3a-61da-4106-83d0-6be0011082f0	153	777b127e-8417-4aba-8a1c-87e7b97c7f21	16	33f417e0-198a-43e1-84e5-85f2005f5f7d	52	organisation	\N	\N	withdrawn	2025-08-16T18:00:00.000Z	f	2025-08-19T18:00:00.000Z	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
218	7a63318a-6ded-4156-8825-45bc2f669374	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	96427815-249d-453e-8786-53b252d633a3	17	6f4bfd34-61a6-47f7-8a61-db7f5932e56d	53	organisation	\N	\N	submitted	2025-08-17T00:00:00.000Z	f	\N	accepted	2155761a-6e85-43a2-8a83-deb7e495aa9f	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
219	dd31415f-b64a-4962-86d2-22742381578d	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	1815fae4-63c1-4427-8808-5704d9a3ffc8	18	cd006a42-6013-421c-8426-401a2d7867b7	54	organisation	\N	\N	submitted	2025-08-17T06:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
220	91ed13cc-cceb-49be-8453-d7d7502e4e13	0063c4ec-d125-4c49-8a54-db41af962c2e	152	0fc9ae36-53b9-4f08-8b9d-a7c561c676cf	19	2332423c-3431-48a7-81e7-5a9ea0df7829	55	organisation	\N	\N	submitted	2025-08-17T12:00:00.000Z	f	\N	accepted	b34c35ed-b921-4420-80cf-b5ccefed8eba	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
221	64fc031d-5d7e-4cf8-83b7-485b20cea81c	e1056e3a-61da-4106-83d0-6be0011082f0	153	d129e442-f5bd-401b-8bfc-69f819c2c607	20	0250ed71-d0a1-4f9a-8af5-d4e5addb4fdc	56	organisation	\N	\N	submitted	2025-08-17T18:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
222	8ec09858-d016-463a-885d-ebf8a3835259	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	19c2b005-9d67-4883-85db-1ab442ee811b	21	be04d2ee-37d9-402a-8a75-d631c0b98a33	57	organisation	\N	\N	submitted	2025-08-18T00:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
223	06a37ef7-dc1e-463d-8aaa-1a454fa580df	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	6016a458-e02a-4307-886b-7d4707973c2f	22	c28f8e1e-aa02-4347-8be6-65e1509827a0	58	organisation	\N	\N	submitted	2025-08-18T06:00:00.000Z	f	\N	accepted	af0ffc8f-fc8b-4237-8593-81df9be93ffc	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
224	4358cfb6-d89a-4c88-87b9-4f49b0009ec4	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d5ff84cf-9439-48e9-8d01-c3a54180bc50	23	538ba1aa-9b8f-4271-8d00-55be62cc16e7	59	organisation	\N	\N	submitted	2025-08-18T12:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
225	a9c4740a-9281-4776-8d98-970d5cedfbfc	e1056e3a-61da-4106-83d0-6be0011082f0	153	\N	\N	84ccf898-bd75-4e85-8321-9c5f978baae2	60	individual	51e519d1-7f39-4d4a-89c5-bbb9c232a132	2	submitted	2025-08-18T18:00:00.000Z	t	\N	accepted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
226	9bd2bccb-7fa3-4662-82c1-ea60a5533800	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	a34ea533-ba2c-455d-8064-365f2b6b3dfb	25	63db5e9a-f29b-4d7b-8b3b-4e395c0c85e3	61	organisation	\N	\N	submitted	2025-08-19T00:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
227	d321c592-d31d-4dbb-8b51-9f1eb552fa54	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	f1b240ba-5c9e-4b8d-8cc4-465156bbacb8	26	3788b393-5f70-4e05-812c-43f7c888c08d	62	organisation	\N	\N	submitted	2025-08-19T06:00:00.000Z	f	\N	accepted	8064641c-1085-48db-8435-acc3e62f2707	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
228	39fd69e3-bf29-4079-8380-c7363bb08fa6	0063c4ec-d125-4c49-8a54-db41af962c2e	152	ef104a70-a6b7-4e4f-89a6-1c1e57d44d65	27	5575ead8-fabc-4c48-8c23-fc1aba37055f	63	organisation	\N	\N	submitted	2025-08-19T12:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
229	8e1add0d-e81c-4c59-831b-4f193579ec73	e1056e3a-61da-4106-83d0-6be0011082f0	153	1f34ba0f-e139-4d74-8645-a6d1358446dd	28	f18fcf56-f309-49e6-8009-3f737b989cb9	64	organisation	\N	\N	submitted	2025-08-19T18:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
230	75283846-1760-4d0d-8778-51bd178b72fd	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	228270be-986d-4a53-8444-ecd7782edf99	29	b4cdefb1-e967-41b2-8ca1-ef13533cc876	65	organisation	\N	\N	submitted	2025-08-20T00:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
231	c91806f3-81f1-4607-8f9b-6cdb671d4a0f	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	4665081c-f8c2-4ba9-843e-dfeb9b39721e	30	f0ef67dc-3138-48eb-8e3e-827ab1186fcb	66	organisation	\N	\N	submitted	2025-08-20T06:00:00.000Z	f	\N	accepted	cdd815d6-8a97-4e75-83f7-be9ccb01c2c9	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
232	c5642404-8ac7-406a-8731-0cf0c6d67623	0063c4ec-d125-4c49-8a54-db41af962c2e	152	b1186166-cf19-4909-865d-3b8b86cf288b	31	789a2dd9-fe15-4090-818a-85b17127c10c	67	organisation	\N	\N	submitted	2025-08-20T12:00:00.000Z	f	\N	accepted	6949c4d8-ec89-42ef-8194-221350eac54d	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
233	4ac380a2-4a0c-4f6f-8aff-e2ed9d144d04	e1056e3a-61da-4106-83d0-6be0011082f0	153	de28a5cf-30fa-438f-8344-c8fab24bfad7	32	70ff1edd-9972-4bb7-8f8a-07ca291442ed	68	organisation	\N	\N	withdrawn	2025-08-20T18:00:00.000Z	f	2025-08-23T18:00:00.000Z	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
234	b34207ee-6a12-43a8-8c64-1ee6b20f526b	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	3ea8fdc3-e5dc-4eb1-82bf-37f6f6eebcfb	33	6dbd23e3-b348-4a59-8f60-d7c52e3e337a	69	organisation	\N	\N	submitted	2025-08-21T00:00:00.000Z	t	\N	accepted	5f33df77-975b-4a90-8678-87a328448bc4	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
235	4ea034ed-d212-43b5-89eb-7cc0a7e84fa3	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	2898f695-5f3a-4494-89b6-6916a66749f1	34	b63ed629-222e-44fb-84c7-172ca211614f	70	organisation	\N	\N	submitted	2025-08-21T06:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
236	79b77098-d6f8-4e08-8ee7-a18b661ab42f	0063c4ec-d125-4c49-8a54-db41af962c2e	152	36aec31b-0460-4a68-863e-8ebdc6a0df10	35	7bfebc19-868a-499e-8ed6-2d886f486c0b	71	organisation	\N	\N	submitted	2025-08-21T12:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
237	b188fe4d-9947-4871-867d-e1192113f1fa	e1056e3a-61da-4106-83d0-6be0011082f0	153	680b6307-e987-4d3b-8ca4-19edb157e197	36	538a4c82-98b6-49ab-86a9-af11cb68da2e	72	organisation	\N	\N	submitted	2025-08-21T18:00:00.000Z	f	\N	accepted	8ba16c24-a324-45fc-8a62-3b95f1d905e6	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
238	ace086d4-58fa-41f1-8988-3e2e88936ccc	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	e81043d8-831b-477f-8c87-e78bd97c8183	37	b95dc08e-0448-48b3-8662-7d1ef1c93868	73	organisation	\N	\N	submitted	2025-08-22T00:00:00.000Z	f	\N	accepted	6260550f-e799-493a-8172-80c49dc2b2b3	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
239	f4f93601-e52b-458e-887d-13cb5de61f9f	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	b34ebf41-d10c-484a-89fb-75c40ee49b96	38	979b8dcf-b2ad-44ef-8aef-6b29d615a48b	74	organisation	\N	\N	submitted	2025-08-22T06:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
240	73f696e3-8dce-46e8-8af0-6e7ad2533ed6	0063c4ec-d125-4c49-8a54-db41af962c2e	152	253fcd3e-e989-4acf-8b34-2c4c50fc6c80	39	18db6483-8e8e-4ec3-8d9f-d0787ebca871	75	organisation	\N	\N	submitted	2025-08-22T12:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
241	bfe7307d-2f7a-41b9-8b0e-210e20386117	e1056e3a-61da-4106-83d0-6be0011082f0	153	2c6fe48c-c5f8-4214-87d7-20aad090f0a1	40	fb6ae17b-6c87-47f7-80c3-a694423486a2	76	organisation	\N	\N	submitted	2025-08-22T18:00:00.000Z	f	\N	accepted	2b9b333f-f76b-4a6e-8b5e-f0eaa1e793a9	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
242	119bd574-3f03-486c-88bd-ccb8c5df8fe1	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	6a3419e1-599d-4327-8695-0e481197ae44	41	0e7c4ca0-d3d2-41f4-8727-a1135d9d2761	77	organisation	\N	\N	submitted	2025-08-23T00:00:00.000Z	f	\N	waitlisted	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
243	2f93b240-afc3-4ee6-8a33-3c611799486d	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	04852d9b-1f59-48a7-8b30-d701df624a94	42	3cb82c24-1cb0-488e-85a0-525652cc0a99	78	organisation	\N	\N	submitted	2025-08-23T06:00:00.000Z	t	\N	accepted	921029ff-f5bd-4fb8-80a5-3f3e8ece9574	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
244	bf8ddbe5-5146-4d0f-8901-1c287ff822b5	0063c4ec-d125-4c49-8a54-db41af962c2e	152	11b700b6-6e29-47c7-832a-8fe86c315e9a	43	e14e49bb-0383-4824-8865-3f6ef2681925	79	organisation	\N	\N	submitted	2025-08-23T12:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
245	3f5c2710-df37-4502-81d2-9b3518982474	e1056e3a-61da-4106-83d0-6be0011082f0	153	9aef64a4-197b-42e1-8784-a4258df5c1cf	44	761e3646-848d-4f82-8685-90cb7c865f09	80	organisation	\N	\N	submitted	2025-08-23T18:00:00.000Z	f	\N	accepted	d3aae1ab-e9fa-4893-8fc1-386c54a163e5	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
246	e547c9b8-96cd-4785-89ce-2706d4f9a964	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	58926212-91de-4e46-82d2-11c7b6aa24b9	45	90938843-2ca5-42a7-806d-fef63add4b13	81	organisation	\N	\N	submitted	2025-08-24T00:00:00.000Z	f	\N	declined	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
247	4333a873-826b-4c4c-8ca0-4ae5f2a3ac4d	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	708927b3-9281-435b-8015-0bdb1eb3ed32	46	4dafb168-91e6-46bf-897a-b223f0950101	82	organisation	\N	\N	submitted	2025-08-24T06:00:00.000Z	f	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
248	1255de94-b085-4852-86d0-3c0916594ce3	0063c4ec-d125-4c49-8a54-db41af962c2e	152	e1baac83-0ef3-4b5c-8079-39f6b941e11a	47	d36c70b7-95df-4834-8ce5-c71b3572b467	83	organisation	\N	\N	submitted	2025-08-24T12:00:00.000Z	f	\N	accepted	3be65251-1bcd-4629-8226-8a4d18c30f9d	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
249	5079f71f-7a39-4bad-80f9-23fd111f6ea7	e1056e3a-61da-4106-83d0-6be0011082f0	153	\N	\N	7e7c4dfc-78db-4c96-8206-bb190105db3d	84	individual	51e519d1-7f39-4d4a-89c5-bbb9c232a132	2	withdrawn	2025-08-24T18:00:00.000Z	f	2025-08-27T18:00:00.000Z	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_score" ("score_sk", "score_id", "application_id", "round_id", "round_sk", "stage_id", "assignment_id", "criterion_id", "criterion", "weight", "score", "submitted_at", "valid_from", "valid_to", "is_current") FROM stdin;
250	29baa774-704d-46d2-8ac0-42c48b5e6cca	1a462bd6-6de6-4ff2-8da3-688bac5d499e	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	e037c8c3-15e7-489b-8063-9efa7d0cf504	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-08-21T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
251	28f61a56-3f85-4d22-8f91-558aee6a2df6	1a462bd6-6de6-4ff2-8da3-688bac5d499e	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	e037c8c3-15e7-489b-8063-9efa7d0cf504	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-08-21T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
252	5f5fe76b-716c-4c10-8f75-4b591eef310b	98a08328-903f-43fa-836c-54e3491ee07b	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	09efd3d0-846a-4888-8f6c-bcd4b65c5e88	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-08-21T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
253	4680bc26-4101-44ec-8f66-5473f5a08822	98a08328-903f-43fa-836c-54e3491ee07b	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	09efd3d0-846a-4888-8f6c-bcd4b65c5e88	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-21T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
254	2e1e6442-536d-4c26-87c1-38d25580315c	98d15020-09a8-43c3-806f-74673b41c78a	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	adbd4f2d-4129-4ea0-8f5a-e538f0dfbac3	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-08-21T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
255	35df5cc6-9e3a-41f0-8cd5-03b02a1298fd	98d15020-09a8-43c3-806f-74673b41c78a	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	adbd4f2d-4129-4ea0-8f5a-e538f0dfbac3	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-08-21T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
256	d26c349f-e948-4d12-80a2-fc7f17340410	85a44bdd-48fd-4bc5-8324-42e8842b745e	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	363b1c6d-7576-40d4-82bd-1b9a14ec09a5	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-08-21T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
257	9e67fb9c-b2d6-4599-81a6-63c7c05815a5	85a44bdd-48fd-4bc5-8324-42e8842b745e	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	363b1c6d-7576-40d4-82bd-1b9a14ec09a5	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-08-21T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
258	ce5a2342-cf55-4e4f-8afc-38d4fc7ffc6c	cce9a20d-09cb-40e1-84ca-69f8a1afdfae	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	28572ee3-7183-43fc-8e95-a7310639cd2d	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-08-22T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
259	259a66d0-d1b8-4d5d-85b7-6117ec78594c	cce9a20d-09cb-40e1-84ca-69f8a1afdfae	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	28572ee3-7183-43fc-8e95-a7310639cd2d	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-08-22T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
260	75dba9d5-6e0c-4dc4-8657-25e11e600256	90fb0f18-ecfd-46c3-8551-578c1f6c98ff	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	16d3f4b3-6c52-4a85-86f5-b33dad2ed33a	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-08-22T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
261	06d3eb9f-48c7-4c0f-884a-c2119936db76	90fb0f18-ecfd-46c3-8551-578c1f6c98ff	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	16d3f4b3-6c52-4a85-86f5-b33dad2ed33a	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-22T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
262	a305794d-cdaa-44a7-8b48-751d5bd2c39e	50709d48-b35a-4b5a-87c6-abba25f67833	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	8713a312-995f-467c-8adb-0aa53ba4eb1b	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-08-22T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
263	ac5c87d6-a032-450a-886b-6056c2ab3cbd	50709d48-b35a-4b5a-87c6-abba25f67833	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	8713a312-995f-467c-8adb-0aa53ba4eb1b	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-08-22T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
264	e6bc1562-97ec-48cd-8d69-3aacf9d17f85	cb92e877-8080-4550-8042-edb0342917df	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	0819951e-5d3e-4909-8d44-b4ed23801ce0	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-08-22T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
265	05dbf890-a4f6-4efc-88e3-ba41b34fa1e6	cb92e877-8080-4550-8042-edb0342917df	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	0819951e-5d3e-4909-8d44-b4ed23801ce0	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-22T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
266	93dba91b-3e55-403a-8daa-20a0588c3e6d	10b41c9a-7d02-49d1-8547-acfde6813753	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	c7843244-2931-47f0-8463-2265f4e1e636	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-08-23T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
267	ca361711-32fd-4cd1-8493-0670a8c454fb	10b41c9a-7d02-49d1-8547-acfde6813753	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	c7843244-2931-47f0-8463-2265f4e1e636	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-08-23T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
268	4e9e4aaa-73a5-4f32-880e-24d385bb27e3	09fb6144-8d35-4a8d-870b-3ce382d26097	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	f9b7d3f0-7875-404b-849b-d1531cef477f	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-08-23T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
269	82136b0f-5f4d-465d-868c-eab35c193ad9	09fb6144-8d35-4a8d-870b-3ce382d26097	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	f9b7d3f0-7875-404b-849b-d1531cef477f	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-23T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
270	990d2357-ae12-42af-898f-1f5bfe583bd0	c1b14c3b-5fe8-454f-8499-f83d1d6e1a2f	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	1303825f-5c63-481b-8c5a-970287558b9b	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-08-23T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
271	db7412f0-6576-444c-8f99-1c167d3f64da	c1b14c3b-5fe8-454f-8499-f83d1d6e1a2f	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	1303825f-5c63-481b-8c5a-970287558b9b	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-23T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
272	ac4095e5-3aec-4f10-8704-1eef0a111499	4aa9f54a-33d2-4614-8a9b-f91b73bb09b9	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	2fcb63a9-b96a-46a1-8902-bf77a346e3fc	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-08-23T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
273	357ba418-8a73-4642-89b7-6ca5e9927d29	4aa9f54a-33d2-4614-8a9b-f91b73bb09b9	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	2fcb63a9-b96a-46a1-8902-bf77a346e3fc	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-08-23T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
274	8ea8fe74-ce09-44a7-8124-ddb85d5191a2	3640c20b-e5b5-4f60-8a37-dcfb65ec1a0e	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	8b4bc587-c6b7-4168-8e63-0c8e29b3e5ee	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-08-24T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
275	3edf3450-205d-4f5f-83a5-a88e9327913f	3640c20b-e5b5-4f60-8a37-dcfb65ec1a0e	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	8b4bc587-c6b7-4168-8e63-0c8e29b3e5ee	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-08-24T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
276	6d613393-01e0-4039-8f94-4af84393d1f4	322f62e1-6f71-41d6-89fd-98f9e481d90e	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	0d30ed76-7ee5-479c-80fb-761f7db46ae8	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-08-24T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
277	08bb17f8-7619-4609-8d16-3c18459b92ca	322f62e1-6f71-41d6-89fd-98f9e481d90e	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	0d30ed76-7ee5-479c-80fb-761f7db46ae8	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-08-24T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
278	ef66159c-0736-4300-8e93-987b364b33c9	223943be-c1da-40ca-8ecf-0d1a2bf74181	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	77df2b08-1d96-446a-81fa-6aeb91934772	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-08-24T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
279	00891c90-5240-424a-865f-97702912d058	223943be-c1da-40ca-8ecf-0d1a2bf74181	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	77df2b08-1d96-446a-81fa-6aeb91934772	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-24T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
280	232b98c9-dce2-4ae9-88bc-c1faf201c750	d3a7770c-b4f4-4f70-8ac0-c5a3e06a4d54	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	f6ed8e23-d743-48fc-8a36-e6202643ed37	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-08-24T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
281	a75e770c-10d0-4753-8ec8-8154d5e8ec6e	d3a7770c-b4f4-4f70-8ac0-c5a3e06a4d54	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	f6ed8e23-d743-48fc-8a36-e6202643ed37	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-08-24T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
282	5928aa85-dc88-401f-839f-f491b0e72ba3	59982217-332d-482d-8939-daf4c8980b01	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	83f9cfad-2d75-4610-8b3b-9b945590290c	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-08-25T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
283	80407ae2-9a2f-4a91-8082-4e29c47185f1	59982217-332d-482d-8939-daf4c8980b01	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	83f9cfad-2d75-4610-8b3b-9b945590290c	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-08-25T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
284	185e67c6-4cf6-4f06-8b28-82bc23ed852e	865ee340-38ee-4477-8c25-cfd6f40047cf	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	d3f3bf78-60fe-4aa7-8eb4-70f863635ece	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-08-25T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
285	85c960e4-1b99-46da-894e-c58626cdc0ed	865ee340-38ee-4477-8c25-cfd6f40047cf	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	d3f3bf78-60fe-4aa7-8eb4-70f863635ece	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-08-25T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
286	92e593c9-df96-44fa-895b-7aa1d6ff5d13	2a8d92b4-78c5-4eb4-8212-b9a30471ba93	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	52184886-3409-45ff-85d5-b5a00397b71d	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-08-25T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
287	6aee586c-fc5e-44a1-8688-9ee55d2a253e	2a8d92b4-78c5-4eb4-8212-b9a30471ba93	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	52184886-3409-45ff-85d5-b5a00397b71d	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-08-25T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
288	6f15bd2e-28b0-4f64-8cfa-32016e482e8d	0bf6b633-f595-408b-8207-7595233f74b4	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	5d9d10e5-7bdd-4656-8be3-7b5ff9902aca	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-08-25T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
289	0d359277-07be-471f-804a-6045c2e5f8cc	0bf6b633-f595-408b-8207-7595233f74b4	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	5d9d10e5-7bdd-4656-8be3-7b5ff9902aca	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-25T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
290	90a4dc3d-83ba-4694-844c-63027c83991d	f26eb658-741b-4128-8c9c-88f0091d3e31	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	d265f9cc-f9ef-4e5b-844e-0344dec002ff	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-08-26T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
291	9936c1df-52a1-4692-8e5e-3b49fd6e80ca	f26eb658-741b-4128-8c9c-88f0091d3e31	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	d265f9cc-f9ef-4e5b-844e-0344dec002ff	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-26T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
292	c1e3fc60-9f92-4c39-87c4-6153c8dc2756	0dba2862-b441-4556-8f56-6d6d080865bf	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	ac763710-9108-4300-8161-f42bd119f32e	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-08-26T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
293	0bf97f54-c4cf-4510-88f3-9b4a1d3a9ee5	0dba2862-b441-4556-8f56-6d6d080865bf	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	ac763710-9108-4300-8161-f42bd119f32e	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-08-26T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
294	3f1d2f3d-547c-41a5-806d-2214d65e1af8	cd8e209e-7d1c-4bc3-85c3-8a966a8efe58	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	a4ba861b-2ca2-43de-8f77-2d3fb1db7285	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-08-26T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
295	fdcccc2c-eef9-4865-8ec8-ebbb9d4c4987	cd8e209e-7d1c-4bc3-85c3-8a966a8efe58	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	a4ba861b-2ca2-43de-8f77-2d3fb1db7285	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-08-26T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
296	8c0715bf-0beb-45d4-88f2-9548027bda0d	49836da0-fbee-48c5-89da-d9b20792452d	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	7aae0dc8-f27e-46fd-8bb6-dda69081cffb	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-08-26T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
297	3451b32c-0818-421c-853a-f45997fdd103	49836da0-fbee-48c5-89da-d9b20792452d	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	7aae0dc8-f27e-46fd-8bb6-dda69081cffb	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-08-26T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
298	afb41eb3-c14c-4590-8b32-cba53898a24c	392f06e1-a593-484d-8aec-f1b0c87b91ca	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	3ed2bec6-1f21-43a9-8b82-826766e4e000	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-08-27T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
299	7861a7ad-063c-460a-8267-e34d587dcd46	392f06e1-a593-484d-8aec-f1b0c87b91ca	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	3ed2bec6-1f21-43a9-8b82-826766e4e000	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-08-27T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
300	2af54b01-79d8-4384-847e-523b744c819c	fd165c52-1a9a-48aa-82df-86629423ad98	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	6f53602e-597b-4530-8259-b35ae3c0453a	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-08-27T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
301	4a10a0e2-52b5-4a87-8bda-07f23179cbc9	fd165c52-1a9a-48aa-82df-86629423ad98	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	6f53602e-597b-4530-8259-b35ae3c0453a	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-27T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
302	6411b9c8-0e9a-42c0-85f8-0732d5e0b485	eaeced77-96db-4069-8d74-df3623f39fb8	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	f8b637c2-55c2-4392-89f9-7cc528c05ab9	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-08-27T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
303	17ab5f29-7e41-4aff-82ca-672222ddecf4	eaeced77-96db-4069-8d74-df3623f39fb8	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	f8b637c2-55c2-4392-89f9-7cc528c05ab9	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-08-27T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
304	42fbd621-d1df-44b0-87c6-3b6730196df3	a385e4a4-0c76-4536-80c1-ad4de1bdab80	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	f1e3e206-13bb-4316-89ed-e4e1c2ce6188	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-08-27T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
305	d60c3c9b-6c49-4d6e-87db-73896ae42069	a385e4a4-0c76-4536-80c1-ad4de1bdab80	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	f1e3e206-13bb-4316-89ed-e4e1c2ce6188	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-08-27T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
306	0b679767-3913-420c-8b21-c12c86cf8838	4c7969ac-4379-475e-86e8-17b643f0c1ee	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	d9d0a815-df51-4abd-853b-50aace7eeb1c	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-08-28T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
307	50251bf6-7c92-476b-84bf-c620dc38a2fc	4c7969ac-4379-475e-86e8-17b643f0c1ee	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	d9d0a815-df51-4abd-853b-50aace7eeb1c	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-08-28T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
308	23c1d024-928d-41d1-8bd9-784df77738fc	968d7184-6089-48aa-8501-0ca14d74a1cb	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	b7947b98-e3e5-45be-8af3-700f20c953a9	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-08-28T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
309	fa2bc0e4-114c-4f90-8494-7e1a6dba955a	968d7184-6089-48aa-8501-0ca14d74a1cb	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	b7947b98-e3e5-45be-8af3-700f20c953a9	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-08-28T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
310	ef13cad6-1e9d-4cd9-8fcd-636f30033be7	8000c7ee-fc12-426e-84b4-bcb2a06c19ec	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	cc40aea7-4da0-43c3-8510-123500194b7f	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-08-28T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
311	e16e6900-c833-4787-8bda-63aba39633ea	8000c7ee-fc12-426e-84b4-bcb2a06c19ec	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	cc40aea7-4da0-43c3-8510-123500194b7f	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-08-28T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
312	91283914-de13-4768-8ee2-eee73a33fb8a	7ebe9d52-2195-4cc9-8f2e-3a0a1261c9b3	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	5b3889fe-ce32-424b-8229-d6b432f5f882	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-08-28T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
313	cec4275e-f6c8-450e-81f0-dc8f735bcb9c	7ebe9d52-2195-4cc9-8f2e-3a0a1261c9b3	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	5b3889fe-ce32-424b-8229-d6b432f5f882	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-08-28T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
314	85876ef1-fd77-4c50-8f2f-c0086dddd524	31a2f74f-f82d-4d19-846c-0415b12cffc7	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	e3fb9559-0bde-4ffc-8452-3fa7cf4b194f	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-08-29T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
315	8ee7ef02-c4d3-4b06-80d3-e220b5b3f616	31a2f74f-f82d-4d19-846c-0415b12cffc7	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	e3fb9559-0bde-4ffc-8452-3fa7cf4b194f	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-08-29T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
316	57b174c1-79e4-4dab-80b9-39ec0feeb5f5	615f7a1b-b139-45c3-8f01-c58e61b1b358	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	d80eaddd-3f8e-471d-8f4e-65f1ae81ec36	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-08-29T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
317	1d57cd95-cd0b-4ca2-8b5b-3e0bb5f237ec	615f7a1b-b139-45c3-8f01-c58e61b1b358	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	d80eaddd-3f8e-471d-8f4e-65f1ae81ec36	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-08-29T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
318	18e58999-e57a-4db7-838a-ab76cc33eeea	ed9a36aa-a638-4f93-8c5a-5a381519cab6	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	185ebda2-416d-43d8-83f8-746b81bb1a38	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-08-29T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
319	a086986a-7dcf-462d-88c9-56da940ad4fd	ed9a36aa-a638-4f93-8c5a-5a381519cab6	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	185ebda2-416d-43d8-83f8-746b81bb1a38	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-08-29T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
320	683c3ba2-5e2f-4735-81ab-eb82b142f790	b0c66bca-2117-4341-8195-56fffbb324a1	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	c2686643-7c98-4422-817c-1f97b6ac8329	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-08-29T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
321	e05fed20-1351-45e0-80ba-cd05c98b04b3	b0c66bca-2117-4341-8195-56fffbb324a1	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	c2686643-7c98-4422-817c-1f97b6ac8329	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-08-29T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
322	36394e2e-467f-4035-8b91-c06fb75f5316	00a75e82-c2ab-4915-8ea1-f36cf48e1c2e	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	5feedea4-9fce-47fd-8155-067a093626b6	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-08-30T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
323	52ffd315-ecb1-4732-832f-3a3c0e33d7f8	00a75e82-c2ab-4915-8ea1-f36cf48e1c2e	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	5feedea4-9fce-47fd-8155-067a093626b6	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-30T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
324	55a256e9-f180-4c57-83cb-8fd68b4a4610	9ab23cd0-d4a9-4b64-83c6-432c39a7c059	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	8514ffaa-ce1c-49d5-8904-e0d1dd6b4f7f	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-08-30T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
325	990d1bb2-d3df-4a90-8cea-ed3ea7b116c9	9ab23cd0-d4a9-4b64-83c6-432c39a7c059	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	8514ffaa-ce1c-49d5-8904-e0d1dd6b4f7f	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-30T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
326	8f7e7aba-0ede-4d1f-8ab9-479af8239bc1	1f01767f-055e-430c-8527-5f8c0f9bec0d	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	468101e4-6adb-4fff-88bb-ef16d8921684	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-08-30T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
327	773421eb-992a-4bbc-8856-cd9bfbb7e8cb	1f01767f-055e-430c-8527-5f8c0f9bec0d	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	468101e4-6adb-4fff-88bb-ef16d8921684	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-08-30T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
328	34a6c879-f8cd-47bf-88b9-3cffcc9bb776	b3acec70-4db5-437b-8713-da38c33fb3b2	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	dd0dac4a-05d9-426a-88a3-0030c9b9fe17	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-08-30T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
329	a9d1111a-7e50-40ec-898f-319f11a0e12c	b3acec70-4db5-437b-8713-da38c33fb3b2	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	dd0dac4a-05d9-426a-88a3-0030c9b9fe17	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-08-30T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
330	69f688d7-2942-46d3-8734-0f67f51fea92	7e9a6c28-38b9-44d0-84d8-283815ca02f0	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	c817b91c-16f4-4f3b-87e4-c36bcc5b9385	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-08-31T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
331	473b08d6-6f52-4d88-8e70-0b4345d59878	7e9a6c28-38b9-44d0-84d8-283815ca02f0	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	c817b91c-16f4-4f3b-87e4-c36bcc5b9385	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-31T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
332	24c6e25a-411c-4413-8a24-5084a41c4df0	7bc40dc6-111d-4f80-845b-7df46c3e3149	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	6360b4c5-e443-4663-8a8c-c71320b77841	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-08-31T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
333	584071e4-8509-41c2-87bc-97ea5c520b8a	7bc40dc6-111d-4f80-845b-7df46c3e3149	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	6360b4c5-e443-4663-8a8c-c71320b77841	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-31T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
334	a2328229-1ff1-4e0b-8be7-409a0044d719	8559704b-684b-4257-8158-2338e28c1322	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	a1ef6cb6-c84e-4e11-837e-672aebf58fe5	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-08-31T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
335	c83c13e9-5eca-4b89-817e-e45a247516e6	8559704b-684b-4257-8158-2338e28c1322	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	a1ef6cb6-c84e-4e11-837e-672aebf58fe5	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-08-31T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
336	6307681f-111f-4a65-8aa3-e6bd2f204b2c	ba81a022-39b7-43ac-89a9-57c69507dde6	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	b8196346-338a-4d51-8fe3-72f1e3076932	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-08-31T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
337	1d863ec3-c24d-475c-880b-8368f9e8ea97	ba81a022-39b7-43ac-89a9-57c69507dde6	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	b8196346-338a-4d51-8fe3-72f1e3076932	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-08-31T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
338	91ce007c-bb17-4224-8a7d-a12f2d2f5b96	50d14a5d-6f91-40e3-8aa6-d4c3ecd6a9f0	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	eabd64a8-57d0-4a77-8b90-a607aeacc3b8	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-09-01T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
339	f5028c05-f6cd-497c-8990-c0b5cfaf0dc7	50d14a5d-6f91-40e3-8aa6-d4c3ecd6a9f0	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	eabd64a8-57d0-4a77-8b90-a607aeacc3b8	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-09-01T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
340	e578f874-2032-41cd-86ac-d1546015e8a2	c2efa287-2bbc-4a40-8a05-3dd962f34ecc	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	7cea4730-cea6-4aef-87e4-2669a03d6d8b	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-09-01T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
341	cc67e728-b48a-4491-892f-94c42d29e5f9	c2efa287-2bbc-4a40-8a05-3dd962f34ecc	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	7cea4730-cea6-4aef-87e4-2669a03d6d8b	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-09-01T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
342	826eb3fe-12dc-49fe-8cd7-ea91237c7887	e9df79b7-c4e9-420a-8ea3-649c68f9a45a	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	8fb4e843-31ad-4539-8d27-9780c805b23c	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-09-01T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
343	2dd19708-525c-4d55-8f63-7f665f5abf5b	e9df79b7-c4e9-420a-8ea3-649c68f9a45a	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	8fb4e843-31ad-4539-8d27-9780c805b23c	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-01T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
344	d79191c9-cd86-4002-8779-4538717d93c5	d76ac6c5-8cc9-44ae-86f1-4dc3650a45c5	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	2972b6e6-f729-4cce-8022-95863645cbe8	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-09-01T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
345	c72f02b0-e135-4f49-8246-209d85b57695	d76ac6c5-8cc9-44ae-86f1-4dc3650a45c5	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	2972b6e6-f729-4cce-8022-95863645cbe8	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-09-01T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
346	b108c261-dcec-4154-8c9d-213fe0015e73	1637fe15-bc17-416d-83de-87bbecbca8af	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	cd64e668-5fe4-4c25-8e48-871fb3d79a1c	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-09-02T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
347	c7d0fbd5-65f1-495f-8bb2-2fa3538d85d7	1637fe15-bc17-416d-83de-87bbecbca8af	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	cd64e668-5fe4-4c25-8e48-871fb3d79a1c	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-09-02T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
348	5c9d84a0-ade6-4979-8186-9231b1b118f3	e2f7dd70-d395-4191-8299-03fac5162edd	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	e04efe98-c515-4b17-8747-a38bcfdcfd7c	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-09-02T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
349	44e44ba2-2659-48b8-8226-eda434d3dfd1	e2f7dd70-d395-4191-8299-03fac5162edd	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	e04efe98-c515-4b17-8747-a38bcfdcfd7c	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-02T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
350	39b49fa0-5aa2-4f79-8fe4-638d93a90922	b4d99409-c027-429b-84c0-d6e558f8ceaa	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	b174819c-3efb-4ff0-8f1f-5d99f8cc3e2f	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-09-02T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
351	c6dbf911-af8f-484c-82d8-eebfdf7f431f	b4d99409-c027-429b-84c0-d6e558f8ceaa	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	b174819c-3efb-4ff0-8f1f-5d99f8cc3e2f	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-09-02T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
352	ea074579-8b77-4d91-8b4b-5f577c8e98a4	fb248a9c-cd99-4b0d-8b9b-243954c73786	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	b1541e04-f8a1-493a-8ef0-e37ea2a61002	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-09-02T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
353	cd8b77f1-91a9-4407-83ad-85f83813c512	fb248a9c-cd99-4b0d-8b9b-243954c73786	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	b1541e04-f8a1-493a-8ef0-e37ea2a61002	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-02T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
354	c08f0348-90f6-433c-8d8e-e8b2a372711d	a915c23c-5213-4112-8866-792b86849ce5	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	bb079b46-e5fc-4c79-8c71-347c8ec066a1	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-09-03T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
355	ac34a8cc-6088-421f-89cf-40036a2f0bdf	a915c23c-5213-4112-8866-792b86849ce5	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	bb079b46-e5fc-4c79-8c71-347c8ec066a1	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-09-03T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
356	88ce731b-98dc-4b49-82a9-c2af5f8584db	c4390087-d8b6-48b5-8323-83e6ce6f69af	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	cdb320e7-f0b9-4dc4-81ad-9e21691f1461	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-09-03T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
357	e0385e05-7ce2-4808-8277-5c05cdfbe8de	c4390087-d8b6-48b5-8323-83e6ce6f69af	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	cdb320e7-f0b9-4dc4-81ad-9e21691f1461	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-09-03T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
358	2d6156cd-99a4-41db-8654-c70041c3e762	0e5ad13e-066e-4ca8-8dc1-57ffa34125a0	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	745c8080-951b-4be1-8495-0a56e8b5a388	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-09-03T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
359	f804a6c2-0f31-4f60-8c69-585a8c928ae3	0e5ad13e-066e-4ca8-8dc1-57ffa34125a0	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	745c8080-951b-4be1-8495-0a56e8b5a388	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-09-03T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
360	32b8d3df-0617-4b1c-8de4-091c58b45bf3	af421d8e-fde1-4402-8b80-937eaeaa6289	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	7aa9a8ca-1d62-4c1e-8f43-ed6c24601c32	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-09-03T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
361	ffcb25d0-a09c-40c5-8609-c6e989e94701	af421d8e-fde1-4402-8b80-937eaeaa6289	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	7aa9a8ca-1d62-4c1e-8f43-ed6c24601c32	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-03T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
362	42f66196-7d4f-45ef-8b09-b557cb1272ef	fdc601f2-1b5b-47a6-8145-db636a5cc3b3	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	fc18ca9f-3703-4447-8ba3-66771fece81b	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-09-04T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
363	4022b46d-3c3c-40a7-8628-7338615e340a	fdc601f2-1b5b-47a6-8145-db636a5cc3b3	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	fc18ca9f-3703-4447-8ba3-66771fece81b	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-04T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
364	05271d52-7190-4304-82e0-3a539387fe36	9f36d168-2006-4d7b-8d8c-1aba0b16bab5	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	9c920003-7d17-4220-84ec-82645efbacc5	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-09-04T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
365	085cfacd-0e47-49c9-8626-daafc9b83c1c	9f36d168-2006-4d7b-8d8c-1aba0b16bab5	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	9c920003-7d17-4220-84ec-82645efbacc5	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-04T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
366	cb22a80a-8bf7-47d4-8b09-cdf93d0c90ad	74b87fa8-49bd-4444-8727-37ec1d09315c	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	1d25f669-c956-4573-8170-fc8c4669011f	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-09-04T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
367	6e1de37e-5c87-4541-8f6e-a6314f1a758f	74b87fa8-49bd-4444-8727-37ec1d09315c	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	1d25f669-c956-4573-8170-fc8c4669011f	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-09-04T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
368	70b05b2c-19da-477e-8fa3-cb78759e290b	3b5122ed-afe4-44f3-8561-0cf51d4822ca	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	1ed08b70-ebf5-40d6-8680-954f781b1f47	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-09-04T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
369	3d5c1085-54f5-47c7-84cc-1e532248ccff	3b5122ed-afe4-44f3-8561-0cf51d4822ca	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	1ed08b70-ebf5-40d6-8680-954f781b1f47	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-09-04T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
370	aed588d7-d9d7-4b17-8e6b-0ac6f678707a	4000be00-1cba-4092-866d-1bf395598c2b	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	06ce2226-e7c2-4e25-89b9-5db2e6a77918	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-09-05T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
371	3ff55488-5adb-4f18-87a5-ae24b465122b	4000be00-1cba-4092-866d-1bf395598c2b	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	06ce2226-e7c2-4e25-89b9-5db2e6a77918	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-09-05T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
372	49bcab62-f4cb-44b7-8467-458708f0c6ba	17ff23a1-d05b-43e5-86c8-7c0d92e65057	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	ea593ee0-6421-4f3b-8ec8-ffda75288362	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-09-05T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
373	f2e62785-0acc-4a95-8e39-972f1afd30f9	17ff23a1-d05b-43e5-86c8-7c0d92e65057	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	ea593ee0-6421-4f3b-8ec8-ffda75288362	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-09-05T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
374	599798b1-5e5d-424d-893c-b522cbd2f546	a611e395-7c07-4b95-8745-ae0217229acd	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	b7de6d45-1fd4-4de2-8afd-5ff927d09276	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-09-05T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
375	0faae7ec-2f53-4581-8db1-fc80ea21a306	a611e395-7c07-4b95-8745-ae0217229acd	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	b7de6d45-1fd4-4de2-8afd-5ff927d09276	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-09-05T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
376	dea4aa56-e4a7-46e5-8f6a-532a7b328422	61ef7f83-8db9-4271-8f43-a8bb5490ecf5	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	f6662234-dc2d-4264-84eb-3334a24cb28f	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-09-05T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
377	76853e9c-0e9b-4fcf-8ef5-150fd53382ed	61ef7f83-8db9-4271-8f43-a8bb5490ecf5	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	f6662234-dc2d-4264-84eb-3334a24cb28f	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-05T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
378	781f07be-dd76-4bed-8407-e0000a3e4eec	7a63318a-6ded-4156-8825-45bc2f669374	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	2ad65619-82e8-4ad3-824a-0009d42dfaaf	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-09-06T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
379	14ce757e-98df-43c6-89a4-f9593d408580	7a63318a-6ded-4156-8825-45bc2f669374	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	2ad65619-82e8-4ad3-824a-0009d42dfaaf	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-06T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
380	3eb85aa7-a550-461f-8e0f-002649119543	dd31415f-b64a-4962-86d2-22742381578d	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	e50878ac-456a-4229-8043-149640165370	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-09-06T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
381	20eb4e62-d23c-4358-8c7b-a48c166ff192	dd31415f-b64a-4962-86d2-22742381578d	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	e50878ac-456a-4229-8043-149640165370	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-06T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
382	746a13b9-a246-4a83-835b-ef03aaa9bf2b	91ed13cc-cceb-49be-8453-d7d7502e4e13	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	ef1247d0-3d26-49c1-836e-a94dd45bd44e	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-09-06T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
383	860679bc-6b81-4de4-8347-b652da990366	91ed13cc-cceb-49be-8453-d7d7502e4e13	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	ef1247d0-3d26-49c1-836e-a94dd45bd44e	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-09-06T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
384	92340b97-5114-406c-87da-8144f12c46f3	64fc031d-5d7e-4cf8-83b7-485b20cea81c	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	3909a467-d2b2-4f63-886d-b6287e41913c	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-09-06T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
385	36c96b2a-32dd-4092-883e-cbdfb5164a48	64fc031d-5d7e-4cf8-83b7-485b20cea81c	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	3909a467-d2b2-4f63-886d-b6287e41913c	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-06T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
386	b33ebb5c-4172-4c89-851d-06d05a1f69d9	8ec09858-d016-463a-885d-ebf8a3835259	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	ac9ad5e2-0e5b-432b-81dd-77b67941ef72	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-09-07T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
387	f879cac9-9214-478f-8f49-1d7d476eb810	8ec09858-d016-463a-885d-ebf8a3835259	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	ac9ad5e2-0e5b-432b-81dd-77b67941ef72	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-07T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
388	5ce0bd22-5df8-4288-8824-00d9da89a936	06a37ef7-dc1e-463d-8aaa-1a454fa580df	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	08253484-cac0-4ffd-8650-6693c5a4f456	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-09-07T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
389	67252d93-b7cf-43c5-83a3-213d7983f170	06a37ef7-dc1e-463d-8aaa-1a454fa580df	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	08253484-cac0-4ffd-8650-6693c5a4f456	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-09-07T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
390	059d1261-863e-4707-8088-b770aba7515f	4358cfb6-d89a-4c88-87b9-4f49b0009ec4	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	4770ff3d-adff-478c-855f-2e30eebfa41b	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-09-07T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
391	fe60b745-62c1-4ce9-89e4-f0de9fa62720	4358cfb6-d89a-4c88-87b9-4f49b0009ec4	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	4770ff3d-adff-478c-855f-2e30eebfa41b	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-07T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
392	ee5ab12d-4e08-4a67-8619-59ff2ceb32f5	a9c4740a-9281-4776-8d98-970d5cedfbfc	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	a7942a87-135a-4387-86fd-6430775ffbc1	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-09-07T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
393	3453b9ae-6395-477e-8a80-b2ae69ba890c	a9c4740a-9281-4776-8d98-970d5cedfbfc	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	a7942a87-135a-4387-86fd-6430775ffbc1	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-09-07T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
394	91b6ae8a-fa82-443d-8df5-461bd743db89	9bd2bccb-7fa3-4662-82c1-ea60a5533800	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	332163d9-e5a3-4774-849d-abaaa18ed663	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-09-08T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
395	859868e5-0bbb-4eb0-80e1-f3818c139d01	9bd2bccb-7fa3-4662-82c1-ea60a5533800	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	332163d9-e5a3-4774-849d-abaaa18ed663	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-08T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
396	643cabf3-61fd-44b0-8364-1f37da6d3065	d321c592-d31d-4dbb-8b51-9f1eb552fa54	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	ec5d4152-6a05-44e6-821d-e9d5331af676	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-09-08T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
397	23b7dafa-9b6f-4165-8386-2c4721a9fd84	d321c592-d31d-4dbb-8b51-9f1eb552fa54	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	ec5d4152-6a05-44e6-821d-e9d5331af676	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-09-08T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
398	f76e1af6-bcff-4ecf-8e5c-0fc199300989	39fd69e3-bf29-4079-8380-c7363bb08fa6	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	9b5f4a42-3330-47e0-8d5c-5d64858c9beb	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-09-08T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
399	276fd1b2-6164-4c6c-883c-7cd23eb2e919	39fd69e3-bf29-4079-8380-c7363bb08fa6	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	9b5f4a42-3330-47e0-8d5c-5d64858c9beb	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-09-08T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
400	7d27dbb3-e284-4fa9-88be-70cd3380f98a	8e1add0d-e81c-4c59-831b-4f193579ec73	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	587fc231-4a09-4ec9-80d6-806dea9b7d94	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-09-08T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
401	cbdca615-9449-4773-8265-fe7933016a9a	8e1add0d-e81c-4c59-831b-4f193579ec73	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	587fc231-4a09-4ec9-80d6-806dea9b7d94	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	3	2025-09-08T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
402	ee766c95-62e3-4c1f-8187-c82cc29dc83e	75283846-1760-4d0d-8778-51bd178b72fd	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	fb23f857-0f60-47a8-8d71-8d69b23cce85	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-09-09T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
403	88efe377-391f-4298-8c0b-a0fc6f7ef990	75283846-1760-4d0d-8778-51bd178b72fd	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	fb23f857-0f60-47a8-8d71-8d69b23cce85	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-09-09T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
404	74b33422-a634-4d0b-8c87-3fc247b72d7e	c91806f3-81f1-4607-8f9b-6cdb671d4a0f	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	eb224725-5f0e-4704-85e9-1f4d08bb8b7e	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-09-09T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
405	5da076b0-99a5-4e8c-8892-f350bb89c440	c91806f3-81f1-4607-8f9b-6cdb671d4a0f	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	eb224725-5f0e-4704-85e9-1f4d08bb8b7e	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-09T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
406	9d822f64-c1b8-4948-871a-0b934de792c8	c5642404-8ac7-406a-8731-0cf0c6d67623	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	fec32251-2e28-4d6d-88e9-19430819a949	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-09-09T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
407	1973af5d-7679-44ff-87b7-e63de885ee68	c5642404-8ac7-406a-8731-0cf0c6d67623	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	fec32251-2e28-4d6d-88e9-19430819a949	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-09-09T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
408	1814e442-f529-4727-898d-01f88e977c3a	4ac380a2-4a0c-4f6f-8aff-e2ed9d144d04	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	ca049eec-fa5b-40a9-8ecd-7e7af5259d9a	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-09-09T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
409	b06ec65d-1997-4198-80f1-ab3a2aaf0422	4ac380a2-4a0c-4f6f-8aff-e2ed9d144d04	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	ca049eec-fa5b-40a9-8ecd-7e7af5259d9a	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-09-09T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
410	0d430b21-de7c-4055-8497-a429675a01c4	b34207ee-6a12-43a8-8c64-1ee6b20f526b	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	60a0ea84-ff3d-4aa8-8a67-140845ad69b6	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-09-10T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
411	a84eef50-f7e8-4f7a-80ba-2cd2d44bea0c	b34207ee-6a12-43a8-8c64-1ee6b20f526b	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	60a0ea84-ff3d-4aa8-8a67-140845ad69b6	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-10T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
412	71213366-2758-4331-840e-6ca79141d822	4ea034ed-d212-43b5-89eb-7cc0a7e84fa3	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	b681831d-d634-460e-8fa3-c3ebe0a0bd1e	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-09-10T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
413	750e882a-7f34-48df-8178-583c7b774e75	4ea034ed-d212-43b5-89eb-7cc0a7e84fa3	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	b681831d-d634-460e-8fa3-c3ebe0a0bd1e	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-09-10T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
414	1dfa8c41-7b15-4544-89ce-6ca63705f613	79b77098-d6f8-4e08-8ee7-a18b661ab42f	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	2a5b500a-bce3-41b1-8a6d-248ae1a194f0	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-09-10T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
415	89a59062-3ff3-4a2f-8b15-aa6af5b0de74	79b77098-d6f8-4e08-8ee7-a18b661ab42f	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	2a5b500a-bce3-41b1-8a6d-248ae1a194f0	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-09-10T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
416	7fff54c5-7ddd-4a28-8293-085d8f39aba5	b188fe4d-9947-4871-867d-e1192113f1fa	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	069341b9-d428-4e85-86b3-48ba03c2a66b	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-09-10T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
417	2697386c-5b4b-4d78-82c1-1c34bc860577	b188fe4d-9947-4871-867d-e1192113f1fa	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	069341b9-d428-4e85-86b3-48ba03c2a66b	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-10T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
418	fe490c2b-893f-4390-8d45-e3698c7fc9d1	ace086d4-58fa-41f1-8988-3e2e88936ccc	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	7bfe30af-4334-4075-80e0-0ebb19073777	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-09-11T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
419	1517ee22-a420-4086-85b1-9b9abd03896b	ace086d4-58fa-41f1-8988-3e2e88936ccc	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	7bfe30af-4334-4075-80e0-0ebb19073777	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-11T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
420	1b41e06b-2f22-4b68-81f4-418e291504c2	f4f93601-e52b-458e-887d-13cb5de61f9f	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	3f2a121b-acc1-493e-8531-86534e118bf1	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-09-11T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
421	e237ac0f-163a-46ab-84b7-108d184e00b0	f4f93601-e52b-458e-887d-13cb5de61f9f	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	3f2a121b-acc1-493e-8531-86534e118bf1	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-11T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
422	e5116d79-d706-4235-8847-096894eb9b56	73f696e3-8dce-46e8-8af0-6e7ad2533ed6	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	26f4cb24-a507-4571-89a8-671a8a0eae54	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-09-11T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
423	e22c2997-5518-4e9e-82e9-90af40a07b55	73f696e3-8dce-46e8-8af0-6e7ad2533ed6	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	26f4cb24-a507-4571-89a8-671a8a0eae54	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-09-11T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
424	64cdd79b-6950-457b-8d61-0ca27e8c48f0	bfe7307d-2f7a-41b9-8b0e-210e20386117	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	5ec47464-4cba-4b25-862f-2a647141a379	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-09-11T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
425	17f7a59c-bcc2-469a-80ce-ec88267782e0	bfe7307d-2f7a-41b9-8b0e-210e20386117	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	5ec47464-4cba-4b25-862f-2a647141a379	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-09-11T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
426	5eb019bc-e7ff-4135-89dd-b11351180fdf	119bd574-3f03-486c-88bd-ccb8c5df8fe1	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	2a0b1fbb-5c16-4a86-80f1-aea48a498289	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-09-12T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
427	47cf298a-76d1-4b0d-8415-75727686226a	119bd574-3f03-486c-88bd-ccb8c5df8fe1	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	2a0b1fbb-5c16-4a86-80f1-aea48a498289	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-09-12T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
428	6dc47746-dcde-4e54-8dce-5c0bc8e2b0bf	2f93b240-afc3-4ee6-8a33-3c611799486d	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	20ab8ce3-36c7-430e-8bb8-80987bd5884d	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-09-12T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
429	0d1ad004-e331-4b30-8ff4-293573905448	2f93b240-afc3-4ee6-8a33-3c611799486d	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	20ab8ce3-36c7-430e-8bb8-80987bd5884d	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-09-12T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
430	c68a2df3-6ecc-48e9-8814-ee7d5c6f81f5	bf8ddbe5-5146-4d0f-8901-1c287ff822b5	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	d963bad5-95c5-4a21-82d1-b9a7af194e0b	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-09-12T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
431	00efa41b-d4cc-44cb-851b-e748ef1fc656	bf8ddbe5-5146-4d0f-8901-1c287ff822b5	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	d963bad5-95c5-4a21-82d1-b9a7af194e0b	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	4	2025-09-12T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
432	5e5abc54-6a62-4cb5-849e-43d6901cb217	3f5c2710-df37-4502-81d2-9b3518982474	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	49d0e93a-cf64-4b18-8b83-1d4d15b17000	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	1	2025-09-12T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
433	8bb3f6bb-8785-4ac7-8a30-3e0130a60b85	3f5c2710-df37-4502-81d2-9b3518982474	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	49d0e93a-cf64-4b18-8b83-1d4d15b17000	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-09-12T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
434	cbcec01e-3d3b-45c9-8277-fd2a28e9bc8b	e547c9b8-96cd-4785-89ce-2706d4f9a964	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	95d8379f-69cf-45ad-8386-9972263c322c	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	3	2025-09-13T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
435	d80ecfc3-0f41-4502-8fd1-2de68bc04531	e547c9b8-96cd-4785-89ce-2706d4f9a964	3e8f3ed9-7998-48b8-8465-7f840ac4c3ce	150	343f3ede-20a3-450c-88dc-d4f19a9314ab	95d8379f-69cf-45ad-8386-9972263c322c	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	2	2025-09-13T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
436	6e173a72-7963-497e-8b3e-6289505dca0b	4333a873-826b-4c4c-8ca0-4ae5f2a3ac4d	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	40efb0a4-5e0e-44c2-84d4-0a1c247c7708	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	5	2025-09-13T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
437	695d0b47-339d-47fe-80d2-b57b263ee9fc	4333a873-826b-4c4c-8ca0-4ae5f2a3ac4d	ccf7a008-d18f-4af6-8f7a-3d8c6248aa08	151	5561b678-5d6f-45d0-88e9-236e56daa623	40efb0a4-5e0e-44c2-84d4-0a1c247c7708	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-09-13T06:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
438	b1ff340a-5f93-490c-8115-01290d6fb63c	1255de94-b085-4852-86d0-3c0916594ce3	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	8bc822ee-f9e7-43eb-8658-678a914ae708	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	2	2025-09-13T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
439	982d4eb8-8938-4add-828b-584046269f5b	1255de94-b085-4852-86d0-3c0916594ce3	0063c4ec-d125-4c49-8a54-db41af962c2e	152	d840b5c1-642d-45cb-87ba-141d9bf8f8c1	8bc822ee-f9e7-43eb-8658-678a914ae708	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	5	2025-09-13T12:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
440	7e6abec9-aa29-48e7-82ac-d60c756ba299	5079f71f-7a39-4bad-80f9-23fd111f6ea7	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	d65d40a9-e102-4da6-87b7-a52ba474ef8b	60c4ff12-ff0b-45b8-816b-9776a10f2ac6	Need	60	4	2025-09-13T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
441	29dc4d4e-a5d0-4b92-8239-97b257b0c867	5079f71f-7a39-4bad-80f9-23fd111f6ea7	e1056e3a-61da-4106-83d0-6be0011082f0	153	1752e331-4582-44ea-8563-a3232733ebd9	d65d40a9-e102-4da6-87b7-a52ba474ef8b	565d48c0-886c-42b1-8df9-06c2f9da9282	Delivery	40	1	2025-09-13T18:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "brg_application_country" ("application_country_sk", "application_country_id", "application_id", "role", "country_code", "position", "valid_from", "valid_to", "is_current") FROM stdin;
442	e564fab2-e054-4172-8c63-a7071fc8ae76	1a462bd6-6de6-4ff2-8da3-688bac5d499e	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
443	09334b0c-a3f9-428e-8c13-258926177a7b	98a08328-903f-43fa-836c-54e3491ee07b	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
444	ff877c97-ee2f-4408-80b2-44c93b626cf7	98d15020-09a8-43c3-806f-74673b41c78a	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
445	ee4d918e-1ba4-4ae7-80eb-6ddd3350fa3c	85a44bdd-48fd-4bc5-8324-42e8842b745e	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
446	28c57ee0-9b09-41a6-8ee5-cbb76b1264b6	cce9a20d-09cb-40e1-84ca-69f8a1afdfae	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
447	72a38631-341b-47e5-8fd2-f6788d56b41a	90fb0f18-ecfd-46c3-8551-578c1f6c98ff	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
448	fb541d54-55a0-4b2d-8834-62ec5c6e3bad	50709d48-b35a-4b5a-87c6-abba25f67833	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
449	6c221c24-5990-4ccb-827b-c4ba3c450374	cb92e877-8080-4550-8042-edb0342917df	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
450	958b9dd6-336c-4b31-8dd2-06fdb2b6b109	10b41c9a-7d02-49d1-8547-acfde6813753	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
451	907cef68-e1df-4eaa-89fb-11e6445955a5	09fb6144-8d35-4a8d-870b-3ce382d26097	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
452	e1d25623-3f4f-4453-8d4b-252dcb03e60b	c1b14c3b-5fe8-454f-8499-f83d1d6e1a2f	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
453	39a8e290-ef32-4ba9-8386-b96691346a9c	4aa9f54a-33d2-4614-8a9b-f91b73bb09b9	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
454	0253ad22-8643-44e1-8f6f-c4fc4bb1a3ca	3640c20b-e5b5-4f60-8a37-dcfb65ec1a0e	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
455	4dfb2a9b-67c7-4dd8-8bea-0114400cd38f	322f62e1-6f71-41d6-89fd-98f9e481d90e	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
456	5be9c7c4-0b9c-430a-8bea-4d3d9d8fcf0c	223943be-c1da-40ca-8ecf-0d1a2bf74181	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
457	21ce34b1-444f-4ba2-8ce8-df7139bf261d	d3a7770c-b4f4-4f70-8ac0-c5a3e06a4d54	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
458	7f01faef-f46f-4354-8833-f79660332783	59982217-332d-482d-8939-daf4c8980b01	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
459	73d8ed04-b930-465b-87c5-b770ceba6d98	865ee340-38ee-4477-8c25-cfd6f40047cf	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
460	be39aee9-95e8-4f5d-8115-bef90c95d91d	2a8d92b4-78c5-4eb4-8212-b9a30471ba93	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
461	f79a2b2c-145f-41f6-8eb3-e0561ce3e59a	0bf6b633-f595-408b-8207-7595233f74b4	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
462	d6457407-ff39-49e0-8fc2-94996337484e	f26eb658-741b-4128-8c9c-88f0091d3e31	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
463	56fed95e-822d-4522-89ac-af7979c25628	0dba2862-b441-4556-8f56-6d6d080865bf	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
464	f12c404d-23cc-49c4-8f7c-c018cb81024e	cd8e209e-7d1c-4bc3-85c3-8a966a8efe58	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
465	9c33b784-1853-460d-870f-f59672c36137	49836da0-fbee-48c5-89da-d9b20792452d	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
466	ed5616f4-096b-4d20-88ac-d28111e15fdd	392f06e1-a593-484d-8aec-f1b0c87b91ca	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
467	521129a0-5b33-4dc0-8809-ba586ff556ec	fd165c52-1a9a-48aa-82df-86629423ad98	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
468	31ad6147-d867-4b57-8860-102acb415038	eaeced77-96db-4069-8d74-df3623f39fb8	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
469	55a445e6-817c-451b-85f5-3490930392d6	a385e4a4-0c76-4536-80c1-ad4de1bdab80	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
470	bd08529a-7cb0-41a1-8b82-e332fc888d45	4c7969ac-4379-475e-86e8-17b643f0c1ee	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
471	9ce31060-6830-44ac-8a04-78a88b43ad57	968d7184-6089-48aa-8501-0ca14d74a1cb	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
472	1896bbb3-75e9-4369-82fd-8e9fe07483bb	8000c7ee-fc12-426e-84b4-bcb2a06c19ec	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
473	4be6ad9f-0461-471f-89b4-2876f6b63317	7ebe9d52-2195-4cc9-8f2e-3a0a1261c9b3	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
474	ceb9ed7c-0fcd-436a-824c-a929963f840b	31a2f74f-f82d-4d19-846c-0415b12cffc7	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
475	a55090c7-c441-468a-8e67-696a51758242	615f7a1b-b139-45c3-8f01-c58e61b1b358	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
476	8fad3610-07ec-46f6-8f1e-f4959764e1be	ed9a36aa-a638-4f93-8c5a-5a381519cab6	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
477	9f6721e4-6ca1-4bbc-87d4-e12f506be72c	b0c66bca-2117-4341-8195-56fffbb324a1	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
478	55637298-0ea7-4bff-8b16-a4b5f8a5f0a4	00a75e82-c2ab-4915-8ea1-f36cf48e1c2e	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
479	8f63809a-3941-4cbb-8843-f7a5cd3d8a74	9ab23cd0-d4a9-4b64-83c6-432c39a7c059	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
480	5b158293-565f-41d6-8b89-4307735566b8	1f01767f-055e-430c-8527-5f8c0f9bec0d	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
481	7eac35d4-b3ed-4735-835d-dee0e33213d8	b3acec70-4db5-437b-8713-da38c33fb3b2	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
482	f96de9db-f974-4c0b-87b4-92ac67058140	7e9a6c28-38b9-44d0-84d8-283815ca02f0	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
483	20be1c3b-61b3-465c-8ff0-bab13a58463b	7bc40dc6-111d-4f80-845b-7df46c3e3149	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
484	b5bf8806-a9a8-463d-80a7-ca1e7eb7ff34	8559704b-684b-4257-8158-2338e28c1322	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
485	4e588184-356a-439d-86da-f3c2d96b2092	ba81a022-39b7-43ac-89a9-57c69507dde6	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
486	944481c2-c7e9-40d5-8428-7389f27eb1c4	50d14a5d-6f91-40e3-8aa6-d4c3ecd6a9f0	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
487	3272061e-aade-47fe-8ff0-6fd5b2108253	c2efa287-2bbc-4a40-8a05-3dd962f34ecc	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
488	7eb2a27c-6fde-4303-8e6a-19cad3bb5f52	e9df79b7-c4e9-420a-8ea3-649c68f9a45a	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
489	ee994ed6-fb0f-4b81-88e9-3f4c64f386b8	d76ac6c5-8cc9-44ae-86f1-4dc3650a45c5	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
490	e8f41665-072a-4386-8564-6707d670f765	1637fe15-bc17-416d-83de-87bbecbca8af	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
491	f5df65a9-e97d-4f32-8260-ac8ba2a40426	e2f7dd70-d395-4191-8299-03fac5162edd	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
492	a2ac09e7-6951-4400-8a8f-24000e4b0a3e	b4d99409-c027-429b-84c0-d6e558f8ceaa	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
493	35126794-38a4-446f-8b2d-0bf80b1dcbd0	fb248a9c-cd99-4b0d-8b9b-243954c73786	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
494	829d156c-7694-48c1-8066-57284be344a4	a915c23c-5213-4112-8866-792b86849ce5	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
495	e1295e9c-43df-465e-8d68-723662607cb8	c4390087-d8b6-48b5-8323-83e6ce6f69af	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
496	49c7476e-dbf7-4d7f-8557-9a212caca2e6	0e5ad13e-066e-4ca8-8dc1-57ffa34125a0	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
497	2af37d3e-826f-4a73-847d-b97e4ea62963	af421d8e-fde1-4402-8b80-937eaeaa6289	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
498	8bf7af4f-b780-447c-8967-98f434cd4374	fdc601f2-1b5b-47a6-8145-db636a5cc3b3	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
499	a96f4fc4-e7d1-473c-8096-3a866ea651f2	9f36d168-2006-4d7b-8d8c-1aba0b16bab5	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
500	6576ba89-9304-4bad-8df5-60a624b5ee38	74b87fa8-49bd-4444-8727-37ec1d09315c	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
501	3e4f93bb-c721-4457-8446-0149a2193e0e	3b5122ed-afe4-44f3-8561-0cf51d4822ca	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
502	4410d6bb-000b-4ceb-8e28-8ba20d3a4673	4000be00-1cba-4092-866d-1bf395598c2b	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
503	ccd00635-24d8-4299-8cdb-fd2c86167222	17ff23a1-d05b-43e5-86c8-7c0d92e65057	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
504	3376f579-56a2-4067-8d8b-f902bd560358	a611e395-7c07-4b95-8745-ae0217229acd	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
505	10ce0a36-d032-44c3-884d-aa4a87b4ae59	61ef7f83-8db9-4271-8f43-a8bb5490ecf5	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
506	8d6c5014-a870-440c-8ac8-6fdc8e0290eb	7a63318a-6ded-4156-8825-45bc2f669374	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
507	2dd39007-d266-4bb8-86f6-5998a7773d54	dd31415f-b64a-4962-86d2-22742381578d	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
508	7a8e1ddc-9038-4214-887c-5fb123bf36f6	91ed13cc-cceb-49be-8453-d7d7502e4e13	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
509	654f524a-3da8-42a1-8995-8510f6ed5a20	64fc031d-5d7e-4cf8-83b7-485b20cea81c	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
510	d17c9f94-fa1a-4234-84b3-defbf0e7084c	8ec09858-d016-463a-885d-ebf8a3835259	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
511	8d14b506-7bf9-41e4-845c-b4d71022f24e	06a37ef7-dc1e-463d-8aaa-1a454fa580df	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
512	d96ff407-8be7-413c-8eb4-ac91743f452d	4358cfb6-d89a-4c88-87b9-4f49b0009ec4	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
513	bccde78c-f159-4e4e-8bf1-1459c9056520	a9c4740a-9281-4776-8d98-970d5cedfbfc	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
514	a21a1bba-0b7f-4908-8f14-c9c0199d0a7f	9bd2bccb-7fa3-4662-82c1-ea60a5533800	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
515	3b4cf752-4d33-4907-82a9-5e41a8b739c4	d321c592-d31d-4dbb-8b51-9f1eb552fa54	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
516	76acd874-010d-4dc4-871a-6335cd20e6e2	39fd69e3-bf29-4079-8380-c7363bb08fa6	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
517	ec2d5792-9f46-4761-81c1-510341f1383e	8e1add0d-e81c-4c59-831b-4f193579ec73	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
518	ba060845-ccdf-404f-8f80-921f45f722f8	75283846-1760-4d0d-8778-51bd178b72fd	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
519	562afd8b-5db9-42e8-843a-f11369b8d278	c91806f3-81f1-4607-8f9b-6cdb671d4a0f	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
520	03d0ce20-6a67-42d9-86fb-0318e54a1a6c	c5642404-8ac7-406a-8731-0cf0c6d67623	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
521	ee97cb5c-ca32-457b-8251-bcaf5b405b49	4ac380a2-4a0c-4f6f-8aff-e2ed9d144d04	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
522	8601a048-593d-47f0-8304-3e48fb97fa9e	b34207ee-6a12-43a8-8c64-1ee6b20f526b	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
523	a274d1c8-84f1-4d30-8ce3-127d4fb9c560	4ea034ed-d212-43b5-89eb-7cc0a7e84fa3	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
524	a272dfd4-6e1b-4756-8779-dc6f83619e91	79b77098-d6f8-4e08-8ee7-a18b661ab42f	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
525	3793e5fa-c6f8-4d32-8dc0-b1af71a9f7fc	b188fe4d-9947-4871-867d-e1192113f1fa	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
526	b843d083-3765-4a7c-8e99-48abf536d999	ace086d4-58fa-41f1-8988-3e2e88936ccc	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
527	1878bc72-c4ab-4321-8bde-2e93d51099ea	f4f93601-e52b-458e-887d-13cb5de61f9f	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
528	e3050231-8d09-432a-82e1-80115c400a80	73f696e3-8dce-46e8-8af0-6e7ad2533ed6	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
529	da2b167a-bbe1-4ef3-8663-3a7d4db65b25	bfe7307d-2f7a-41b9-8b0e-210e20386117	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
530	d2c36b0e-0263-4803-891a-b9896ab0a7bf	119bd574-3f03-486c-88bd-ccb8c5df8fe1	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
531	1242452b-c6f7-470b-870c-426db20d0d21	2f93b240-afc3-4ee6-8a33-3c611799486d	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
532	4061451e-c817-481f-807c-de647d673b39	bf8ddbe5-5146-4d0f-8901-1c287ff822b5	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
533	cda07ac3-a598-4454-8e06-7714531fcff4	3f5c2710-df37-4502-81d2-9b3518982474	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
534	a28eb6a6-6b11-4ea9-8bfa-0e14a50beec3	e547c9b8-96cd-4785-89ce-2706d4f9a964	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
535	f7722acf-ce2d-4547-80db-f74cd7c3dcb5	4333a873-826b-4c4c-8ca0-4ae5f2a3ac4d	work	GB	0	2026-02-02T08:00:00.000Z	\N	t
536	00177a66-d63a-4628-8f7a-38ebeeee3d74	1255de94-b085-4852-86d0-3c0916594ce3	work	KE	0	2026-02-02T08:00:00.000Z	\N	t
537	40935800-3d4d-43e4-896c-7caac1c36af1	5079f71f-7a39-4bad-80f9-23fd111f6ea7	work	IE	0	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "brg_application_field" ("application_field_sk", "application_field_id", "application_id", "field", "field_label", "field_type", "value", "value_label", "value_number", "value_minor", "currency", "value_date", "valid_from", "valid_to", "is_current") FROM stdin;
538	1a462bd6-6de6-4ff2-8da3-688bac5d499e:region:north	1a462bd6-6de6-4ff2-8da3-688bac5d499e	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
539	1a462bd6-6de6-4ff2-8da3-688bac5d499e:reach	1a462bd6-6de6-4ff2-8da3-688bac5d499e	reach	People reached	number	0.5	0.5	0.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
540	98a08328-903f-43fa-836c-54e3491ee07b:region:north	98a08328-903f-43fa-836c-54e3491ee07b	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
541	98a08328-903f-43fa-836c-54e3491ee07b:reach	98a08328-903f-43fa-836c-54e3491ee07b	reach	People reached	number	1.5	1.5	1.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
542	98d15020-09a8-43c3-806f-74673b41c78a:region:north	98d15020-09a8-43c3-806f-74673b41c78a	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
543	98d15020-09a8-43c3-806f-74673b41c78a:reach	98d15020-09a8-43c3-806f-74673b41c78a	reach	People reached	number	2.5	2.5	2.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
544	85a44bdd-48fd-4bc5-8324-42e8842b745e:region:north	85a44bdd-48fd-4bc5-8324-42e8842b745e	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
545	85a44bdd-48fd-4bc5-8324-42e8842b745e:reach	85a44bdd-48fd-4bc5-8324-42e8842b745e	reach	People reached	number	3.5	3.5	3.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
546	cce9a20d-09cb-40e1-84ca-69f8a1afdfae:region:north	cce9a20d-09cb-40e1-84ca-69f8a1afdfae	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
547	cce9a20d-09cb-40e1-84ca-69f8a1afdfae:reach	cce9a20d-09cb-40e1-84ca-69f8a1afdfae	reach	People reached	number	4.5	4.5	4.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
548	90fb0f18-ecfd-46c3-8551-578c1f6c98ff:region:north	90fb0f18-ecfd-46c3-8551-578c1f6c98ff	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
549	90fb0f18-ecfd-46c3-8551-578c1f6c98ff:reach	90fb0f18-ecfd-46c3-8551-578c1f6c98ff	reach	People reached	number	5.5	5.5	5.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
550	50709d48-b35a-4b5a-87c6-abba25f67833:region:north	50709d48-b35a-4b5a-87c6-abba25f67833	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
551	50709d48-b35a-4b5a-87c6-abba25f67833:reach	50709d48-b35a-4b5a-87c6-abba25f67833	reach	People reached	number	6.5	6.5	6.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
552	cb92e877-8080-4550-8042-edb0342917df:region:north	cb92e877-8080-4550-8042-edb0342917df	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
553	cb92e877-8080-4550-8042-edb0342917df:reach	cb92e877-8080-4550-8042-edb0342917df	reach	People reached	number	7.5	7.5	7.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
554	10b41c9a-7d02-49d1-8547-acfde6813753:region:north	10b41c9a-7d02-49d1-8547-acfde6813753	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
555	10b41c9a-7d02-49d1-8547-acfde6813753:reach	10b41c9a-7d02-49d1-8547-acfde6813753	reach	People reached	number	8.5	8.5	8.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
556	09fb6144-8d35-4a8d-870b-3ce382d26097:region:north	09fb6144-8d35-4a8d-870b-3ce382d26097	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
557	09fb6144-8d35-4a8d-870b-3ce382d26097:reach	09fb6144-8d35-4a8d-870b-3ce382d26097	reach	People reached	number	9.5	9.5	9.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
558	c1b14c3b-5fe8-454f-8499-f83d1d6e1a2f:region:north	c1b14c3b-5fe8-454f-8499-f83d1d6e1a2f	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
559	c1b14c3b-5fe8-454f-8499-f83d1d6e1a2f:reach	c1b14c3b-5fe8-454f-8499-f83d1d6e1a2f	reach	People reached	number	10.5	10.5	10.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
560	4aa9f54a-33d2-4614-8a9b-f91b73bb09b9:region:north	4aa9f54a-33d2-4614-8a9b-f91b73bb09b9	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
561	4aa9f54a-33d2-4614-8a9b-f91b73bb09b9:reach	4aa9f54a-33d2-4614-8a9b-f91b73bb09b9	reach	People reached	number	11.5	11.5	11.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
562	3640c20b-e5b5-4f60-8a37-dcfb65ec1a0e:region:north	3640c20b-e5b5-4f60-8a37-dcfb65ec1a0e	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
563	3640c20b-e5b5-4f60-8a37-dcfb65ec1a0e:reach	3640c20b-e5b5-4f60-8a37-dcfb65ec1a0e	reach	People reached	number	12.5	12.5	12.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
564	322f62e1-6f71-41d6-89fd-98f9e481d90e:region:north	322f62e1-6f71-41d6-89fd-98f9e481d90e	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
565	322f62e1-6f71-41d6-89fd-98f9e481d90e:reach	322f62e1-6f71-41d6-89fd-98f9e481d90e	reach	People reached	number	13.5	13.5	13.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
566	223943be-c1da-40ca-8ecf-0d1a2bf74181:region:north	223943be-c1da-40ca-8ecf-0d1a2bf74181	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
567	223943be-c1da-40ca-8ecf-0d1a2bf74181:reach	223943be-c1da-40ca-8ecf-0d1a2bf74181	reach	People reached	number	14.5	14.5	14.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
568	d3a7770c-b4f4-4f70-8ac0-c5a3e06a4d54:region:north	d3a7770c-b4f4-4f70-8ac0-c5a3e06a4d54	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
569	d3a7770c-b4f4-4f70-8ac0-c5a3e06a4d54:reach	d3a7770c-b4f4-4f70-8ac0-c5a3e06a4d54	reach	People reached	number	15.5	15.5	15.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
570	59982217-332d-482d-8939-daf4c8980b01:region:north	59982217-332d-482d-8939-daf4c8980b01	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
571	59982217-332d-482d-8939-daf4c8980b01:reach	59982217-332d-482d-8939-daf4c8980b01	reach	People reached	number	16.5	16.5	16.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
572	865ee340-38ee-4477-8c25-cfd6f40047cf:region:north	865ee340-38ee-4477-8c25-cfd6f40047cf	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
573	865ee340-38ee-4477-8c25-cfd6f40047cf:reach	865ee340-38ee-4477-8c25-cfd6f40047cf	reach	People reached	number	17.5	17.5	17.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
574	2a8d92b4-78c5-4eb4-8212-b9a30471ba93:region:north	2a8d92b4-78c5-4eb4-8212-b9a30471ba93	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
575	2a8d92b4-78c5-4eb4-8212-b9a30471ba93:reach	2a8d92b4-78c5-4eb4-8212-b9a30471ba93	reach	People reached	number	18.5	18.5	18.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
576	0bf6b633-f595-408b-8207-7595233f74b4:region:north	0bf6b633-f595-408b-8207-7595233f74b4	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
577	0bf6b633-f595-408b-8207-7595233f74b4:reach	0bf6b633-f595-408b-8207-7595233f74b4	reach	People reached	number	19.5	19.5	19.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
578	f26eb658-741b-4128-8c9c-88f0091d3e31:region:north	f26eb658-741b-4128-8c9c-88f0091d3e31	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
579	f26eb658-741b-4128-8c9c-88f0091d3e31:reach	f26eb658-741b-4128-8c9c-88f0091d3e31	reach	People reached	number	20.5	20.5	20.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
580	0dba2862-b441-4556-8f56-6d6d080865bf:region:north	0dba2862-b441-4556-8f56-6d6d080865bf	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
581	0dba2862-b441-4556-8f56-6d6d080865bf:reach	0dba2862-b441-4556-8f56-6d6d080865bf	reach	People reached	number	21.5	21.5	21.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
582	cd8e209e-7d1c-4bc3-85c3-8a966a8efe58:region:north	cd8e209e-7d1c-4bc3-85c3-8a966a8efe58	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
583	cd8e209e-7d1c-4bc3-85c3-8a966a8efe58:reach	cd8e209e-7d1c-4bc3-85c3-8a966a8efe58	reach	People reached	number	22.5	22.5	22.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
584	49836da0-fbee-48c5-89da-d9b20792452d:region:north	49836da0-fbee-48c5-89da-d9b20792452d	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
585	49836da0-fbee-48c5-89da-d9b20792452d:reach	49836da0-fbee-48c5-89da-d9b20792452d	reach	People reached	number	23.5	23.5	23.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
586	392f06e1-a593-484d-8aec-f1b0c87b91ca:region:north	392f06e1-a593-484d-8aec-f1b0c87b91ca	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
587	392f06e1-a593-484d-8aec-f1b0c87b91ca:reach	392f06e1-a593-484d-8aec-f1b0c87b91ca	reach	People reached	number	24.5	24.5	24.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
588	fd165c52-1a9a-48aa-82df-86629423ad98:region:north	fd165c52-1a9a-48aa-82df-86629423ad98	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
589	fd165c52-1a9a-48aa-82df-86629423ad98:reach	fd165c52-1a9a-48aa-82df-86629423ad98	reach	People reached	number	25.5	25.5	25.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
590	eaeced77-96db-4069-8d74-df3623f39fb8:region:north	eaeced77-96db-4069-8d74-df3623f39fb8	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
591	eaeced77-96db-4069-8d74-df3623f39fb8:reach	eaeced77-96db-4069-8d74-df3623f39fb8	reach	People reached	number	26.5	26.5	26.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
592	a385e4a4-0c76-4536-80c1-ad4de1bdab80:region:north	a385e4a4-0c76-4536-80c1-ad4de1bdab80	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
593	a385e4a4-0c76-4536-80c1-ad4de1bdab80:reach	a385e4a4-0c76-4536-80c1-ad4de1bdab80	reach	People reached	number	27.5	27.5	27.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
594	4c7969ac-4379-475e-86e8-17b643f0c1ee:region:north	4c7969ac-4379-475e-86e8-17b643f0c1ee	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
595	4c7969ac-4379-475e-86e8-17b643f0c1ee:reach	4c7969ac-4379-475e-86e8-17b643f0c1ee	reach	People reached	number	28.5	28.5	28.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
596	968d7184-6089-48aa-8501-0ca14d74a1cb:region:north	968d7184-6089-48aa-8501-0ca14d74a1cb	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
597	968d7184-6089-48aa-8501-0ca14d74a1cb:reach	968d7184-6089-48aa-8501-0ca14d74a1cb	reach	People reached	number	29.5	29.5	29.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
598	8000c7ee-fc12-426e-84b4-bcb2a06c19ec:region:north	8000c7ee-fc12-426e-84b4-bcb2a06c19ec	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
599	8000c7ee-fc12-426e-84b4-bcb2a06c19ec:reach	8000c7ee-fc12-426e-84b4-bcb2a06c19ec	reach	People reached	number	30.5	30.5	30.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
600	7ebe9d52-2195-4cc9-8f2e-3a0a1261c9b3:region:north	7ebe9d52-2195-4cc9-8f2e-3a0a1261c9b3	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
601	7ebe9d52-2195-4cc9-8f2e-3a0a1261c9b3:reach	7ebe9d52-2195-4cc9-8f2e-3a0a1261c9b3	reach	People reached	number	31.5	31.5	31.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
602	31a2f74f-f82d-4d19-846c-0415b12cffc7:region:north	31a2f74f-f82d-4d19-846c-0415b12cffc7	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
603	31a2f74f-f82d-4d19-846c-0415b12cffc7:reach	31a2f74f-f82d-4d19-846c-0415b12cffc7	reach	People reached	number	32.5	32.5	32.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
604	615f7a1b-b139-45c3-8f01-c58e61b1b358:region:north	615f7a1b-b139-45c3-8f01-c58e61b1b358	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
605	615f7a1b-b139-45c3-8f01-c58e61b1b358:reach	615f7a1b-b139-45c3-8f01-c58e61b1b358	reach	People reached	number	33.5	33.5	33.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
606	ed9a36aa-a638-4f93-8c5a-5a381519cab6:region:north	ed9a36aa-a638-4f93-8c5a-5a381519cab6	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
607	ed9a36aa-a638-4f93-8c5a-5a381519cab6:reach	ed9a36aa-a638-4f93-8c5a-5a381519cab6	reach	People reached	number	34.5	34.5	34.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
608	b0c66bca-2117-4341-8195-56fffbb324a1:region:north	b0c66bca-2117-4341-8195-56fffbb324a1	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
609	b0c66bca-2117-4341-8195-56fffbb324a1:reach	b0c66bca-2117-4341-8195-56fffbb324a1	reach	People reached	number	35.5	35.5	35.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
610	00a75e82-c2ab-4915-8ea1-f36cf48e1c2e:region:north	00a75e82-c2ab-4915-8ea1-f36cf48e1c2e	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
611	00a75e82-c2ab-4915-8ea1-f36cf48e1c2e:reach	00a75e82-c2ab-4915-8ea1-f36cf48e1c2e	reach	People reached	number	36.5	36.5	36.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
612	9ab23cd0-d4a9-4b64-83c6-432c39a7c059:region:north	9ab23cd0-d4a9-4b64-83c6-432c39a7c059	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
613	9ab23cd0-d4a9-4b64-83c6-432c39a7c059:reach	9ab23cd0-d4a9-4b64-83c6-432c39a7c059	reach	People reached	number	37.5	37.5	37.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
614	1f01767f-055e-430c-8527-5f8c0f9bec0d:region:north	1f01767f-055e-430c-8527-5f8c0f9bec0d	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
615	1f01767f-055e-430c-8527-5f8c0f9bec0d:reach	1f01767f-055e-430c-8527-5f8c0f9bec0d	reach	People reached	number	38.5	38.5	38.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
616	b3acec70-4db5-437b-8713-da38c33fb3b2:region:north	b3acec70-4db5-437b-8713-da38c33fb3b2	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
617	b3acec70-4db5-437b-8713-da38c33fb3b2:reach	b3acec70-4db5-437b-8713-da38c33fb3b2	reach	People reached	number	39.5	39.5	39.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
618	7e9a6c28-38b9-44d0-84d8-283815ca02f0:region:north	7e9a6c28-38b9-44d0-84d8-283815ca02f0	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
619	7e9a6c28-38b9-44d0-84d8-283815ca02f0:reach	7e9a6c28-38b9-44d0-84d8-283815ca02f0	reach	People reached	number	40.5	40.5	40.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
620	7bc40dc6-111d-4f80-845b-7df46c3e3149:region:north	7bc40dc6-111d-4f80-845b-7df46c3e3149	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
621	7bc40dc6-111d-4f80-845b-7df46c3e3149:reach	7bc40dc6-111d-4f80-845b-7df46c3e3149	reach	People reached	number	41.5	41.5	41.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
622	8559704b-684b-4257-8158-2338e28c1322:region:north	8559704b-684b-4257-8158-2338e28c1322	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
623	8559704b-684b-4257-8158-2338e28c1322:reach	8559704b-684b-4257-8158-2338e28c1322	reach	People reached	number	42.5	42.5	42.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
624	ba81a022-39b7-43ac-89a9-57c69507dde6:region:north	ba81a022-39b7-43ac-89a9-57c69507dde6	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
625	ba81a022-39b7-43ac-89a9-57c69507dde6:reach	ba81a022-39b7-43ac-89a9-57c69507dde6	reach	People reached	number	43.5	43.5	43.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
626	50d14a5d-6f91-40e3-8aa6-d4c3ecd6a9f0:region:north	50d14a5d-6f91-40e3-8aa6-d4c3ecd6a9f0	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
627	50d14a5d-6f91-40e3-8aa6-d4c3ecd6a9f0:reach	50d14a5d-6f91-40e3-8aa6-d4c3ecd6a9f0	reach	People reached	number	44.5	44.5	44.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
628	c2efa287-2bbc-4a40-8a05-3dd962f34ecc:region:north	c2efa287-2bbc-4a40-8a05-3dd962f34ecc	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
629	c2efa287-2bbc-4a40-8a05-3dd962f34ecc:reach	c2efa287-2bbc-4a40-8a05-3dd962f34ecc	reach	People reached	number	45.5	45.5	45.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
630	e9df79b7-c4e9-420a-8ea3-649c68f9a45a:region:north	e9df79b7-c4e9-420a-8ea3-649c68f9a45a	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
631	e9df79b7-c4e9-420a-8ea3-649c68f9a45a:reach	e9df79b7-c4e9-420a-8ea3-649c68f9a45a	reach	People reached	number	46.5	46.5	46.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
632	d76ac6c5-8cc9-44ae-86f1-4dc3650a45c5:region:north	d76ac6c5-8cc9-44ae-86f1-4dc3650a45c5	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
633	d76ac6c5-8cc9-44ae-86f1-4dc3650a45c5:reach	d76ac6c5-8cc9-44ae-86f1-4dc3650a45c5	reach	People reached	number	47.5	47.5	47.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
634	1637fe15-bc17-416d-83de-87bbecbca8af:region:north	1637fe15-bc17-416d-83de-87bbecbca8af	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
635	1637fe15-bc17-416d-83de-87bbecbca8af:reach	1637fe15-bc17-416d-83de-87bbecbca8af	reach	People reached	number	48.5	48.5	48.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
636	e2f7dd70-d395-4191-8299-03fac5162edd:region:north	e2f7dd70-d395-4191-8299-03fac5162edd	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
637	e2f7dd70-d395-4191-8299-03fac5162edd:reach	e2f7dd70-d395-4191-8299-03fac5162edd	reach	People reached	number	49.5	49.5	49.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
638	b4d99409-c027-429b-84c0-d6e558f8ceaa:region:north	b4d99409-c027-429b-84c0-d6e558f8ceaa	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
639	b4d99409-c027-429b-84c0-d6e558f8ceaa:reach	b4d99409-c027-429b-84c0-d6e558f8ceaa	reach	People reached	number	50.5	50.5	50.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
640	fb248a9c-cd99-4b0d-8b9b-243954c73786:region:north	fb248a9c-cd99-4b0d-8b9b-243954c73786	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
641	fb248a9c-cd99-4b0d-8b9b-243954c73786:reach	fb248a9c-cd99-4b0d-8b9b-243954c73786	reach	People reached	number	51.5	51.5	51.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
642	a915c23c-5213-4112-8866-792b86849ce5:region:north	a915c23c-5213-4112-8866-792b86849ce5	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
643	a915c23c-5213-4112-8866-792b86849ce5:reach	a915c23c-5213-4112-8866-792b86849ce5	reach	People reached	number	52.5	52.5	52.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
644	c4390087-d8b6-48b5-8323-83e6ce6f69af:region:north	c4390087-d8b6-48b5-8323-83e6ce6f69af	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
645	c4390087-d8b6-48b5-8323-83e6ce6f69af:reach	c4390087-d8b6-48b5-8323-83e6ce6f69af	reach	People reached	number	53.5	53.5	53.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
646	0e5ad13e-066e-4ca8-8dc1-57ffa34125a0:region:north	0e5ad13e-066e-4ca8-8dc1-57ffa34125a0	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
647	0e5ad13e-066e-4ca8-8dc1-57ffa34125a0:reach	0e5ad13e-066e-4ca8-8dc1-57ffa34125a0	reach	People reached	number	54.5	54.5	54.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
648	af421d8e-fde1-4402-8b80-937eaeaa6289:region:north	af421d8e-fde1-4402-8b80-937eaeaa6289	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
649	af421d8e-fde1-4402-8b80-937eaeaa6289:reach	af421d8e-fde1-4402-8b80-937eaeaa6289	reach	People reached	number	55.5	55.5	55.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
650	fdc601f2-1b5b-47a6-8145-db636a5cc3b3:region:north	fdc601f2-1b5b-47a6-8145-db636a5cc3b3	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
651	fdc601f2-1b5b-47a6-8145-db636a5cc3b3:reach	fdc601f2-1b5b-47a6-8145-db636a5cc3b3	reach	People reached	number	56.5	56.5	56.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
652	9f36d168-2006-4d7b-8d8c-1aba0b16bab5:region:north	9f36d168-2006-4d7b-8d8c-1aba0b16bab5	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
653	9f36d168-2006-4d7b-8d8c-1aba0b16bab5:reach	9f36d168-2006-4d7b-8d8c-1aba0b16bab5	reach	People reached	number	57.5	57.5	57.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
654	74b87fa8-49bd-4444-8727-37ec1d09315c:region:north	74b87fa8-49bd-4444-8727-37ec1d09315c	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
655	74b87fa8-49bd-4444-8727-37ec1d09315c:reach	74b87fa8-49bd-4444-8727-37ec1d09315c	reach	People reached	number	58.5	58.5	58.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
656	3b5122ed-afe4-44f3-8561-0cf51d4822ca:region:north	3b5122ed-afe4-44f3-8561-0cf51d4822ca	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
657	3b5122ed-afe4-44f3-8561-0cf51d4822ca:reach	3b5122ed-afe4-44f3-8561-0cf51d4822ca	reach	People reached	number	59.5	59.5	59.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
658	4000be00-1cba-4092-866d-1bf395598c2b:region:north	4000be00-1cba-4092-866d-1bf395598c2b	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
659	4000be00-1cba-4092-866d-1bf395598c2b:reach	4000be00-1cba-4092-866d-1bf395598c2b	reach	People reached	number	60.5	60.5	60.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
660	17ff23a1-d05b-43e5-86c8-7c0d92e65057:region:north	17ff23a1-d05b-43e5-86c8-7c0d92e65057	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
661	17ff23a1-d05b-43e5-86c8-7c0d92e65057:reach	17ff23a1-d05b-43e5-86c8-7c0d92e65057	reach	People reached	number	61.5	61.5	61.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
662	a611e395-7c07-4b95-8745-ae0217229acd:region:north	a611e395-7c07-4b95-8745-ae0217229acd	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
663	a611e395-7c07-4b95-8745-ae0217229acd:reach	a611e395-7c07-4b95-8745-ae0217229acd	reach	People reached	number	62.5	62.5	62.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
664	61ef7f83-8db9-4271-8f43-a8bb5490ecf5:region:north	61ef7f83-8db9-4271-8f43-a8bb5490ecf5	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
665	61ef7f83-8db9-4271-8f43-a8bb5490ecf5:reach	61ef7f83-8db9-4271-8f43-a8bb5490ecf5	reach	People reached	number	63.5	63.5	63.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
666	7a63318a-6ded-4156-8825-45bc2f669374:region:north	7a63318a-6ded-4156-8825-45bc2f669374	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
667	7a63318a-6ded-4156-8825-45bc2f669374:reach	7a63318a-6ded-4156-8825-45bc2f669374	reach	People reached	number	64.5	64.5	64.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
668	dd31415f-b64a-4962-86d2-22742381578d:region:north	dd31415f-b64a-4962-86d2-22742381578d	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
669	dd31415f-b64a-4962-86d2-22742381578d:reach	dd31415f-b64a-4962-86d2-22742381578d	reach	People reached	number	65.5	65.5	65.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
670	91ed13cc-cceb-49be-8453-d7d7502e4e13:region:north	91ed13cc-cceb-49be-8453-d7d7502e4e13	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
671	91ed13cc-cceb-49be-8453-d7d7502e4e13:reach	91ed13cc-cceb-49be-8453-d7d7502e4e13	reach	People reached	number	66.5	66.5	66.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
672	64fc031d-5d7e-4cf8-83b7-485b20cea81c:region:north	64fc031d-5d7e-4cf8-83b7-485b20cea81c	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
673	64fc031d-5d7e-4cf8-83b7-485b20cea81c:reach	64fc031d-5d7e-4cf8-83b7-485b20cea81c	reach	People reached	number	67.5	67.5	67.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
674	8ec09858-d016-463a-885d-ebf8a3835259:region:north	8ec09858-d016-463a-885d-ebf8a3835259	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
675	8ec09858-d016-463a-885d-ebf8a3835259:reach	8ec09858-d016-463a-885d-ebf8a3835259	reach	People reached	number	68.5	68.5	68.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
676	06a37ef7-dc1e-463d-8aaa-1a454fa580df:region:north	06a37ef7-dc1e-463d-8aaa-1a454fa580df	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
677	06a37ef7-dc1e-463d-8aaa-1a454fa580df:reach	06a37ef7-dc1e-463d-8aaa-1a454fa580df	reach	People reached	number	69.5	69.5	69.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
678	4358cfb6-d89a-4c88-87b9-4f49b0009ec4:region:north	4358cfb6-d89a-4c88-87b9-4f49b0009ec4	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
679	4358cfb6-d89a-4c88-87b9-4f49b0009ec4:reach	4358cfb6-d89a-4c88-87b9-4f49b0009ec4	reach	People reached	number	70.5	70.5	70.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
680	a9c4740a-9281-4776-8d98-970d5cedfbfc:region:north	a9c4740a-9281-4776-8d98-970d5cedfbfc	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
681	a9c4740a-9281-4776-8d98-970d5cedfbfc:reach	a9c4740a-9281-4776-8d98-970d5cedfbfc	reach	People reached	number	71.5	71.5	71.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
682	9bd2bccb-7fa3-4662-82c1-ea60a5533800:region:north	9bd2bccb-7fa3-4662-82c1-ea60a5533800	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
683	9bd2bccb-7fa3-4662-82c1-ea60a5533800:reach	9bd2bccb-7fa3-4662-82c1-ea60a5533800	reach	People reached	number	72.5	72.5	72.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
684	d321c592-d31d-4dbb-8b51-9f1eb552fa54:region:north	d321c592-d31d-4dbb-8b51-9f1eb552fa54	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
685	d321c592-d31d-4dbb-8b51-9f1eb552fa54:reach	d321c592-d31d-4dbb-8b51-9f1eb552fa54	reach	People reached	number	73.5	73.5	73.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
686	39fd69e3-bf29-4079-8380-c7363bb08fa6:region:north	39fd69e3-bf29-4079-8380-c7363bb08fa6	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
687	39fd69e3-bf29-4079-8380-c7363bb08fa6:reach	39fd69e3-bf29-4079-8380-c7363bb08fa6	reach	People reached	number	74.5	74.5	74.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
688	8e1add0d-e81c-4c59-831b-4f193579ec73:region:north	8e1add0d-e81c-4c59-831b-4f193579ec73	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
689	8e1add0d-e81c-4c59-831b-4f193579ec73:reach	8e1add0d-e81c-4c59-831b-4f193579ec73	reach	People reached	number	75.5	75.5	75.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
690	75283846-1760-4d0d-8778-51bd178b72fd:region:north	75283846-1760-4d0d-8778-51bd178b72fd	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
691	75283846-1760-4d0d-8778-51bd178b72fd:reach	75283846-1760-4d0d-8778-51bd178b72fd	reach	People reached	number	76.5	76.5	76.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
692	c91806f3-81f1-4607-8f9b-6cdb671d4a0f:region:north	c91806f3-81f1-4607-8f9b-6cdb671d4a0f	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
693	c91806f3-81f1-4607-8f9b-6cdb671d4a0f:reach	c91806f3-81f1-4607-8f9b-6cdb671d4a0f	reach	People reached	number	77.5	77.5	77.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
694	c5642404-8ac7-406a-8731-0cf0c6d67623:region:north	c5642404-8ac7-406a-8731-0cf0c6d67623	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
695	c5642404-8ac7-406a-8731-0cf0c6d67623:reach	c5642404-8ac7-406a-8731-0cf0c6d67623	reach	People reached	number	78.5	78.5	78.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
696	4ac380a2-4a0c-4f6f-8aff-e2ed9d144d04:region:north	4ac380a2-4a0c-4f6f-8aff-e2ed9d144d04	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
697	4ac380a2-4a0c-4f6f-8aff-e2ed9d144d04:reach	4ac380a2-4a0c-4f6f-8aff-e2ed9d144d04	reach	People reached	number	79.5	79.5	79.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
698	b34207ee-6a12-43a8-8c64-1ee6b20f526b:region:north	b34207ee-6a12-43a8-8c64-1ee6b20f526b	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
699	b34207ee-6a12-43a8-8c64-1ee6b20f526b:reach	b34207ee-6a12-43a8-8c64-1ee6b20f526b	reach	People reached	number	80.5	80.5	80.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
700	4ea034ed-d212-43b5-89eb-7cc0a7e84fa3:region:north	4ea034ed-d212-43b5-89eb-7cc0a7e84fa3	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
701	4ea034ed-d212-43b5-89eb-7cc0a7e84fa3:reach	4ea034ed-d212-43b5-89eb-7cc0a7e84fa3	reach	People reached	number	81.5	81.5	81.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
702	79b77098-d6f8-4e08-8ee7-a18b661ab42f:region:north	79b77098-d6f8-4e08-8ee7-a18b661ab42f	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
703	79b77098-d6f8-4e08-8ee7-a18b661ab42f:reach	79b77098-d6f8-4e08-8ee7-a18b661ab42f	reach	People reached	number	82.5	82.5	82.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
704	b188fe4d-9947-4871-867d-e1192113f1fa:region:north	b188fe4d-9947-4871-867d-e1192113f1fa	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
705	b188fe4d-9947-4871-867d-e1192113f1fa:reach	b188fe4d-9947-4871-867d-e1192113f1fa	reach	People reached	number	83.5	83.5	83.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
706	ace086d4-58fa-41f1-8988-3e2e88936ccc:region:north	ace086d4-58fa-41f1-8988-3e2e88936ccc	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
707	ace086d4-58fa-41f1-8988-3e2e88936ccc:reach	ace086d4-58fa-41f1-8988-3e2e88936ccc	reach	People reached	number	84.5	84.5	84.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
708	f4f93601-e52b-458e-887d-13cb5de61f9f:region:north	f4f93601-e52b-458e-887d-13cb5de61f9f	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
709	f4f93601-e52b-458e-887d-13cb5de61f9f:reach	f4f93601-e52b-458e-887d-13cb5de61f9f	reach	People reached	number	85.5	85.5	85.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
710	73f696e3-8dce-46e8-8af0-6e7ad2533ed6:region:north	73f696e3-8dce-46e8-8af0-6e7ad2533ed6	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
711	73f696e3-8dce-46e8-8af0-6e7ad2533ed6:reach	73f696e3-8dce-46e8-8af0-6e7ad2533ed6	reach	People reached	number	86.5	86.5	86.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
712	bfe7307d-2f7a-41b9-8b0e-210e20386117:region:north	bfe7307d-2f7a-41b9-8b0e-210e20386117	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
713	bfe7307d-2f7a-41b9-8b0e-210e20386117:reach	bfe7307d-2f7a-41b9-8b0e-210e20386117	reach	People reached	number	87.5	87.5	87.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
714	119bd574-3f03-486c-88bd-ccb8c5df8fe1:region:north	119bd574-3f03-486c-88bd-ccb8c5df8fe1	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
715	119bd574-3f03-486c-88bd-ccb8c5df8fe1:reach	119bd574-3f03-486c-88bd-ccb8c5df8fe1	reach	People reached	number	88.5	88.5	88.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
716	2f93b240-afc3-4ee6-8a33-3c611799486d:region:north	2f93b240-afc3-4ee6-8a33-3c611799486d	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
717	2f93b240-afc3-4ee6-8a33-3c611799486d:reach	2f93b240-afc3-4ee6-8a33-3c611799486d	reach	People reached	number	89.5	89.5	89.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
718	bf8ddbe5-5146-4d0f-8901-1c287ff822b5:region:north	bf8ddbe5-5146-4d0f-8901-1c287ff822b5	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
719	bf8ddbe5-5146-4d0f-8901-1c287ff822b5:reach	bf8ddbe5-5146-4d0f-8901-1c287ff822b5	reach	People reached	number	90.5	90.5	90.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
720	3f5c2710-df37-4502-81d2-9b3518982474:region:north	3f5c2710-df37-4502-81d2-9b3518982474	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
721	3f5c2710-df37-4502-81d2-9b3518982474:reach	3f5c2710-df37-4502-81d2-9b3518982474	reach	People reached	number	91.5	91.5	91.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
722	e547c9b8-96cd-4785-89ce-2706d4f9a964:region:north	e547c9b8-96cd-4785-89ce-2706d4f9a964	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
723	e547c9b8-96cd-4785-89ce-2706d4f9a964:reach	e547c9b8-96cd-4785-89ce-2706d4f9a964	reach	People reached	number	92.5	92.5	92.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
724	4333a873-826b-4c4c-8ca0-4ae5f2a3ac4d:region:north	4333a873-826b-4c4c-8ca0-4ae5f2a3ac4d	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
725	4333a873-826b-4c4c-8ca0-4ae5f2a3ac4d:reach	4333a873-826b-4c4c-8ca0-4ae5f2a3ac4d	reach	People reached	number	93.5	93.5	93.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
726	1255de94-b085-4852-86d0-3c0916594ce3:region:north	1255de94-b085-4852-86d0-3c0916594ce3	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
727	1255de94-b085-4852-86d0-3c0916594ce3:reach	1255de94-b085-4852-86d0-3c0916594ce3	reach	People reached	number	94.5	94.5	94.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
728	5079f71f-7a39-4bad-80f9-23fd111f6ea7:region:north	5079f71f-7a39-4bad-80f9-23fd111f6ea7	region	Region	choice	north	North	\N	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
729	5079f71f-7a39-4bad-80f9-23fd111f6ea7:reach	5079f71f-7a39-4bad-80f9-23fd111f6ea7	reach	People reached	number	95.5	95.5	95.5	\N	\N	\N	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_budget_line" ("budget_line_sk", "budget_line_id", "application_id", "category", "year", "quarter", "planned_minor", "contracted_minor", "actual_minor", "position", "valid_from", "valid_to", "is_current") FROM stdin;
730	5ce374b8-203a-4f4d-809d-08aaa2942161	1a462bd6-6de6-4ff2-8da3-688bac5d499e	Staff	2026	\N	150050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
731	9efee11d-ceff-49fb-85a4-af0317a49218	98a08328-903f-43fa-836c-54e3491ee07b	Staff	2026	1	151050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
732	b323e16a-606c-45ba-8349-904e4343528d	98d15020-09a8-43c3-806f-74673b41c78a	Premises	2026	\N	152050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
733	838ade37-f777-40f0-831f-41ebfbbe9de3	85a44bdd-48fd-4bc5-8324-42e8842b745e	Equipment	2026	1	153050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
734	253d0529-79ea-470b-8f1a-29096e04792e	cce9a20d-09cb-40e1-84ca-69f8a1afdfae	Equipment	2026	\N	154050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
735	c5743445-4d9a-4b18-8b47-9af7750e7425	90fb0f18-ecfd-46c3-8551-578c1f6c98ff	Premises	2026	1	155050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
736	91b524da-69cc-4169-80ad-2c574cab07ec	50709d48-b35a-4b5a-87c6-abba25f67833	Premises	2026	\N	156050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
737	42908055-f5b8-4d74-8a8f-c685fc8d695c	cb92e877-8080-4550-8042-edb0342917df	Premises	2026	1	157050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
738	90dd8416-397d-49bd-83af-bf72ff6f569f	10b41c9a-7d02-49d1-8547-acfde6813753	Equipment	2026	\N	158050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
739	2b28f712-7005-4251-8f6f-d3bf8d15c0d2	09fb6144-8d35-4a8d-870b-3ce382d26097	Premises	2026	1	159050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
740	a8e63aeb-a7e1-4ae3-897f-483d6ac3890e	c1b14c3b-5fe8-454f-8499-f83d1d6e1a2f	Premises	2026	\N	160050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
741	028efac7-612e-4099-8a06-7d547232b51f	4aa9f54a-33d2-4614-8a9b-f91b73bb09b9	Equipment	2026	1	161050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
742	232ec7f0-8407-4a26-87f6-a8f0f8e5eacd	3640c20b-e5b5-4f60-8a37-dcfb65ec1a0e	Equipment	2026	\N	162050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
743	24e55004-de11-4f85-808c-63a03c1adb5b	322f62e1-6f71-41d6-89fd-98f9e481d90e	Equipment	2026	1	163050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
744	7b85dff8-b049-4ff1-8981-219f792b8d0f	223943be-c1da-40ca-8ecf-0d1a2bf74181	Staff	2026	\N	164050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
745	0773e7d4-60b0-452a-8535-0e1de8619483	d3a7770c-b4f4-4f70-8ac0-c5a3e06a4d54	Staff	2026	1	165050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
746	ea0e37cc-4bb1-448d-85e8-8a417133534a	59982217-332d-482d-8939-daf4c8980b01	Premises	2026	\N	166050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
747	262d9a0b-16da-4031-8f67-25d4ccc81f43	865ee340-38ee-4477-8c25-cfd6f40047cf	Equipment	2026	1	167050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
748	1199a316-0110-482e-8a63-b0dcef176218	2a8d92b4-78c5-4eb4-8212-b9a30471ba93	Premises	2026	\N	168050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
749	f6727c9f-2fbb-49ec-8be0-81d3aa622037	0bf6b633-f595-408b-8207-7595233f74b4	Equipment	2026	1	169050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
750	94b0c2ae-1964-4edd-81e3-f0d4bfcb4165	f26eb658-741b-4128-8c9c-88f0091d3e31	Staff	2026	\N	170050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
751	0bd1834c-d6df-453d-8aca-21c459328bcf	0dba2862-b441-4556-8f56-6d6d080865bf	Staff	2026	1	171050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
752	64f349b8-a55e-40f4-8f75-85b05c954967	cd8e209e-7d1c-4bc3-85c3-8a966a8efe58	Equipment	2026	\N	172050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
753	6bd922ae-ee71-4bc8-8927-5ae56fcba142	49836da0-fbee-48c5-89da-d9b20792452d	Equipment	2026	1	173050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
754	5f064c37-4bba-40f1-8ce6-eda7e30cbd79	392f06e1-a593-484d-8aec-f1b0c87b91ca	Staff	2026	\N	174050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
755	9414217f-1bd0-4a2d-8d26-369e12caa5f2	fd165c52-1a9a-48aa-82df-86629423ad98	Premises	2026	1	175050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
756	b673fccd-2141-4e99-83c4-73e0a6740bf9	eaeced77-96db-4069-8d74-df3623f39fb8	Equipment	2026	\N	176050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
757	4e18d9c9-d203-49f2-869b-ebb028dd4fa4	a385e4a4-0c76-4536-80c1-ad4de1bdab80	Equipment	2026	1	177050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
758	0b8a82d6-c9ea-4afa-8600-da46a078162d	4c7969ac-4379-475e-86e8-17b643f0c1ee	Staff	2026	\N	178050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
759	cf5c1719-46ef-4caf-85f9-71508f44ff60	968d7184-6089-48aa-8501-0ca14d74a1cb	Premises	2026	1	179050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
760	01c9a5a0-6c99-4cfc-88a0-bb17ad52ada8	8000c7ee-fc12-426e-84b4-bcb2a06c19ec	Staff	2026	\N	180050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
761	1bd7bcd5-f032-48bc-8cb8-03d911429dc1	7ebe9d52-2195-4cc9-8f2e-3a0a1261c9b3	Premises	2026	1	181050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
762	86861c49-0831-4f20-8992-8d92403b4b3f	31a2f74f-f82d-4d19-846c-0415b12cffc7	Equipment	2026	\N	182050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
763	55dcd066-823a-4bcd-81c9-e445f8b1cd86	615f7a1b-b139-45c3-8f01-c58e61b1b358	Staff	2026	1	183050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
764	56fc52fd-c283-4449-8368-7b187d893251	ed9a36aa-a638-4f93-8c5a-5a381519cab6	Premises	2026	\N	184050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
765	36f176c6-2954-48fb-894e-e073d679bde6	b0c66bca-2117-4341-8195-56fffbb324a1	Premises	2026	1	185050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
766	75bb4fe8-775d-4534-8913-62064464ecb4	00a75e82-c2ab-4915-8ea1-f36cf48e1c2e	Premises	2026	\N	186050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
767	8ca6bf47-8db6-4dfc-8645-e76e0eef2f77	9ab23cd0-d4a9-4b64-83c6-432c39a7c059	Equipment	2026	1	187050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
768	4ed5b96c-c0fc-4b91-85ac-dc2f3ca7c07e	1f01767f-055e-430c-8527-5f8c0f9bec0d	Premises	2026	\N	188050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
769	b52c9bed-5e67-4736-809b-a0bcd87a8ffc	b3acec70-4db5-437b-8713-da38c33fb3b2	Premises	2026	1	189050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
770	7aa13024-1832-4c6c-8033-726c6d229d50	7e9a6c28-38b9-44d0-84d8-283815ca02f0	Staff	2026	\N	190050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
771	f9c34c48-8ce0-43bd-84a8-fa764c3d6a39	7bc40dc6-111d-4f80-845b-7df46c3e3149	Staff	2026	1	191050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
772	bb5ef2cd-78e3-4673-8340-1feee4c611ec	8559704b-684b-4257-8158-2338e28c1322	Premises	2026	\N	192050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
773	70a28779-8cfd-4f03-86fc-1acd570102a1	ba81a022-39b7-43ac-89a9-57c69507dde6	Premises	2026	1	193050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
774	252650d3-dfcc-4614-8576-be9203021075	50d14a5d-6f91-40e3-8aa6-d4c3ecd6a9f0	Staff	2026	\N	194050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
775	eba31858-6ae1-4936-8efd-75c25dcb52e3	c2efa287-2bbc-4a40-8a05-3dd962f34ecc	Equipment	2026	1	195050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
776	fd533c66-5c7d-440d-84c6-bdc5fc88882a	e9df79b7-c4e9-420a-8ea3-649c68f9a45a	Staff	2026	\N	196050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
777	9a9f8de0-083c-4711-875d-64be2638dacd	d76ac6c5-8cc9-44ae-86f1-4dc3650a45c5	Premises	2026	1	197050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
778	27317251-86fd-4cde-8416-66d2b51cd545	1637fe15-bc17-416d-83de-87bbecbca8af	Premises	2026	\N	198050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
779	58af1570-0001-4681-87f5-79f7dc7674cf	e2f7dd70-d395-4191-8299-03fac5162edd	Premises	2026	1	199050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
780	abac96e0-7a6d-43f5-8155-0bafc09d046e	b4d99409-c027-429b-84c0-d6e558f8ceaa	Premises	2026	\N	200050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
781	5da54c18-2cc2-4f1e-8561-28504179067d	fb248a9c-cd99-4b0d-8b9b-243954c73786	Premises	2026	1	201050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
782	b64a5e3f-6488-47b0-83d4-9f4e871c18bb	a915c23c-5213-4112-8866-792b86849ce5	Premises	2026	\N	202050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
783	04f97b03-bf4a-41c3-8e81-852ffd16c402	c4390087-d8b6-48b5-8323-83e6ce6f69af	Premises	2026	1	203050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
784	03418a41-e00a-43dc-816c-d05a2bce8e3c	0e5ad13e-066e-4ca8-8dc1-57ffa34125a0	Equipment	2026	\N	204050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
785	611a2c03-19e5-49d7-8435-9b49f8cab194	af421d8e-fde1-4402-8b80-937eaeaa6289	Staff	2026	1	205050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
786	30b24b00-42b1-4c93-83ca-628fcc65b2c5	fdc601f2-1b5b-47a6-8145-db636a5cc3b3	Premises	2026	\N	206050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
787	30c86a59-9bed-47a8-8324-8c1fe75aed37	9f36d168-2006-4d7b-8d8c-1aba0b16bab5	Staff	2026	1	207050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
788	a2ffd100-d7b9-493d-8691-e8ffe9f0c259	74b87fa8-49bd-4444-8727-37ec1d09315c	Premises	2026	\N	208050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
789	05a472ef-a608-48fa-8805-82d69b8ce403	3b5122ed-afe4-44f3-8561-0cf51d4822ca	Equipment	2026	1	209050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
790	83b0c851-9ada-48ea-8d4d-eda17fd06c58	4000be00-1cba-4092-866d-1bf395598c2b	Staff	2026	\N	210050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
791	625f330e-526f-45f7-89f5-0c687a6042fb	17ff23a1-d05b-43e5-86c8-7c0d92e65057	Premises	2026	1	211050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
792	8dda0aad-9003-4f14-822b-69556fb1739e	a611e395-7c07-4b95-8745-ae0217229acd	Premises	2026	\N	212050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
793	9ddae744-1847-4bc8-8d59-1433c42a068c	61ef7f83-8db9-4271-8f43-a8bb5490ecf5	Equipment	2026	1	213050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
794	ef52b9bd-8252-47f1-88d5-bfb1d306b44e	7a63318a-6ded-4156-8825-45bc2f669374	Staff	2026	\N	214050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
795	6fce4cda-e83b-4425-8ec9-350bc54c4042	dd31415f-b64a-4962-86d2-22742381578d	Staff	2026	1	215050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
796	ae7ab04c-f660-4435-87ee-5ddcca655cc9	91ed13cc-cceb-49be-8453-d7d7502e4e13	Staff	2026	\N	216050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
797	7ecceec2-18e3-41cd-8e91-10158a41b832	64fc031d-5d7e-4cf8-83b7-485b20cea81c	Premises	2026	1	217050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
798	b038bb4e-d170-4e46-87d2-a2aa841732cf	8ec09858-d016-463a-885d-ebf8a3835259	Premises	2026	\N	218050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
799	56f5f030-e6d5-4cae-8ed1-2555965d9bbd	06a37ef7-dc1e-463d-8aaa-1a454fa580df	Staff	2026	1	219050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
800	75d9098e-7e3d-435b-8c38-c731b7fc7287	4358cfb6-d89a-4c88-87b9-4f49b0009ec4	Premises	2026	\N	220050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
801	bbc0ea88-c499-4eb3-8868-f281e2fba786	a9c4740a-9281-4776-8d98-970d5cedfbfc	Equipment	2026	1	221050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
802	78f6e0b7-c1c2-4296-8c11-1857b7869872	9bd2bccb-7fa3-4662-82c1-ea60a5533800	Equipment	2026	\N	222050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
803	9248647d-037f-4d56-87d5-dba2c22b6852	d321c592-d31d-4dbb-8b51-9f1eb552fa54	Staff	2026	1	223050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
804	86c15c29-f3d5-4ed8-87d2-751d0cf4815a	39fd69e3-bf29-4079-8380-c7363bb08fa6	Staff	2026	\N	224050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
805	c3f1ae8e-d97d-49ed-89a2-1d1552812362	8e1add0d-e81c-4c59-831b-4f193579ec73	Staff	2026	1	225050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
806	1058c0bd-4b41-4d57-860a-a5c610f89a8c	75283846-1760-4d0d-8778-51bd178b72fd	Equipment	2026	\N	226050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
807	de5b59ff-29d0-41ac-89ad-b64a57ae2821	c91806f3-81f1-4607-8f9b-6cdb671d4a0f	Equipment	2026	1	227050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
808	605e6ca2-6dd6-4b4e-8807-1f9401121100	c5642404-8ac7-406a-8731-0cf0c6d67623	Premises	2026	\N	228050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
809	953cf073-4647-48a3-85a1-5f1c9a8ec6c6	4ac380a2-4a0c-4f6f-8aff-e2ed9d144d04	Equipment	2026	1	229050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
810	e5bca444-79c2-4661-8ecb-66a7bebc5af6	b34207ee-6a12-43a8-8c64-1ee6b20f526b	Staff	2026	\N	230050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
811	9509acdd-8729-4c34-8766-6f9172931157	4ea034ed-d212-43b5-89eb-7cc0a7e84fa3	Equipment	2026	1	231050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
812	ec693405-c101-4d14-87f7-de5a28d5f500	79b77098-d6f8-4e08-8ee7-a18b661ab42f	Staff	2026	\N	232050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
813	cb4d1db2-10fb-4989-887c-c69ff4e2c965	b188fe4d-9947-4871-867d-e1192113f1fa	Premises	2026	1	233050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
814	d4646617-b2fb-4392-8350-cf704a8dd57c	ace086d4-58fa-41f1-8988-3e2e88936ccc	Staff	2026	\N	234050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
815	0d9bfd1a-953d-4e14-8448-4682860f6e70	f4f93601-e52b-458e-887d-13cb5de61f9f	Equipment	2026	1	235050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
816	ecec6f62-93eb-4882-8dd7-2fdd65770d7c	73f696e3-8dce-46e8-8af0-6e7ad2533ed6	Equipment	2026	\N	236050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
817	36d0af63-f2a4-493b-82e3-19def492d838	bfe7307d-2f7a-41b9-8b0e-210e20386117	Staff	2026	1	237050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
818	aee507ae-cba7-4237-8cd8-0115f4f32465	119bd574-3f03-486c-88bd-ccb8c5df8fe1	Premises	2026	\N	238050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
819	b6db4af5-a712-4694-828c-a6e1e95bd85c	2f93b240-afc3-4ee6-8a33-3c611799486d	Staff	2026	1	239050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
820	9d3cf97f-3155-432e-8127-cb3e9a487afc	bf8ddbe5-5146-4d0f-8901-1c287ff822b5	Premises	2026	\N	240050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
821	744bf512-b48f-428a-8cc2-b32bd25a95d9	3f5c2710-df37-4502-81d2-9b3518982474	Premises	2026	1	241050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
822	b2325ee1-49cf-431f-86d9-d9d73177de42	e547c9b8-96cd-4785-89ce-2706d4f9a964	Equipment	2026	\N	242050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
823	b0512566-c1b1-44ad-8894-bb1e6ac110a4	4333a873-826b-4c4c-8ca0-4ae5f2a3ac4d	Staff	2026	1	243050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
824	a7609b1a-b9df-4bcd-8e98-1a247987182d	1255de94-b085-4852-86d0-3c0916594ce3	Equipment	2026	\N	244050	150000	\N	0	2026-02-02T08:00:00.000Z	\N	t
825	a640720b-df34-478c-84c4-6b6933c52fe5	5079f71f-7a39-4bad-80f9-23fd111f6ea7	Equipment	2026	1	245050	\N	\N	0	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_instalment" ("instalment_sk", "instalment_id", "application_id", "commitment_id", "due_on", "amount_minor", "currency", "basis", "condition", "paid_on", "sent_at", "settled_on", "position", "valid_from", "valid_to", "is_current") FROM stdin;
826	632a8fda-bfed-49f1-8df0-3b224b4863e5	85a44bdd-48fd-4bc5-8324-42e8842b745e	80983cd0-b1e4-4b22-8dc2-ef6ee2b8266f	2025-12-29	670425	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
827	1648ad37-fec9-4c0c-8d0d-9d7e28e5f19b	85a44bdd-48fd-4bc5-8324-42e8842b745e	80983cd0-b1e4-4b22-8dc2-ef6ee2b8266f	2026-03-29	670425	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
828	10a594b8-cdab-4e3e-8d17-a4174098ccff	90fb0f18-ecfd-46c3-8551-578c1f6c98ff	68ec93c4-a5d1-4303-831c-84621c737485	2025-12-29	984175	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
829	71d3909c-cb1e-4f20-8294-ea01b565bda3	90fb0f18-ecfd-46c3-8551-578c1f6c98ff	68ec93c4-a5d1-4303-831c-84621c737485	2026-03-29	984175	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
830	7738601f-ade6-42a0-8e46-6bc410c1a1c4	50709d48-b35a-4b5a-87c6-abba25f67833	93240be7-97e4-4e2f-879c-d91f58792129	2025-12-29	551200	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
831	f4ed42d2-3c23-40c0-89b1-47dedee7b5ec	50709d48-b35a-4b5a-87c6-abba25f67833	93240be7-97e4-4e2f-879c-d91f58792129	2026-03-29	551200	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
832	ba87e736-cb63-4b2a-86c1-8cc4645c9fe2	09fb6144-8d35-4a8d-870b-3ce382d26097	785feb92-e7b3-4641-8199-bdb5406be858	2025-12-29	1366950	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
833	d46b2acb-ed67-4ba9-8a9f-4ac390e32907	09fb6144-8d35-4a8d-870b-3ce382d26097	785feb92-e7b3-4641-8199-bdb5406be858	2026-03-29	1366950	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
834	3d846c08-4916-485c-8f00-ceae5a8d2334	c1b14c3b-5fe8-454f-8499-f83d1d6e1a2f	b98675d6-5575-491a-8947-d531ab39d088	2025-12-29	507275	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
835	e8d35a45-fd64-4be1-8a74-e7b0b651203f	c1b14c3b-5fe8-454f-8499-f83d1d6e1a2f	b98675d6-5575-491a-8947-d531ab39d088	2026-03-29	507275	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
836	c4673b7b-c21d-42f7-879a-1effb0df7a17	322f62e1-6f71-41d6-89fd-98f9e481d90e	05b75b8c-49e7-43f4-8635-9fe184e0478e	2025-12-29	1360675	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
837	b0ffd051-a430-473f-8dbc-a4baf9190d5b	322f62e1-6f71-41d6-89fd-98f9e481d90e	05b75b8c-49e7-43f4-8635-9fe184e0478e	2026-03-29	1360675	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
838	17306c83-429e-4816-821c-79dbd04b477b	223943be-c1da-40ca-8ecf-0d1a2bf74181	ef41fed6-44b3-47e1-8438-538fdb4dd737	2025-12-29	758275	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
839	934dc7b2-7c4c-4b4b-8ae8-bb236432af11	223943be-c1da-40ca-8ecf-0d1a2bf74181	ef41fed6-44b3-47e1-8438-538fdb4dd737	2026-03-29	758275	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
840	f99441d6-039e-49fd-8794-e422ff24592a	59982217-332d-482d-8939-daf4c8980b01	7d6947fa-7236-4bc7-8dcf-789ebd93ed54	2025-12-29	1184975	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
841	6f45184c-70a2-419a-846d-88bb62eba142	59982217-332d-482d-8939-daf4c8980b01	7d6947fa-7236-4bc7-8dcf-789ebd93ed54	2026-03-29	1184975	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
842	0f1d68bf-05f7-4220-8541-dd77cde2bfa3	cd8e209e-7d1c-4bc3-85c3-8a966a8efe58	271f69f0-ca8e-47b2-8d13-9d3bf7591d0c	2025-12-29	275100	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
843	9f55a0ed-7926-4076-8852-50e06a99e3ba	cd8e209e-7d1c-4bc3-85c3-8a966a8efe58	271f69f0-ca8e-47b2-8d13-9d3bf7591d0c	2026-03-29	275100	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
844	3f3fb47b-9880-4a63-84fa-eceecf5a52fb	392f06e1-a593-484d-8aec-f1b0c87b91ca	3b380761-6bca-4e09-8a80-dd3e72e2753a	2025-12-29	406875	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
845	05672f92-cc6d-471c-801f-e9af381fb665	392f06e1-a593-484d-8aec-f1b0c87b91ca	3b380761-6bca-4e09-8a80-dd3e72e2753a	2026-03-29	406875	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
846	9846eb65-73cc-4607-8602-5e719be2deab	ed9a36aa-a638-4f93-8c5a-5a381519cab6	e7f3284c-af23-4047-877c-80420983a030	2025-12-29	1379500	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
847	170a7a66-01e5-43f5-8d4a-92e267025bbd	ed9a36aa-a638-4f93-8c5a-5a381519cab6	e7f3284c-af23-4047-877c-80420983a030	2026-03-29	1379500	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
848	7b14330b-267c-445a-8db2-ba673b4d5402	b0c66bca-2117-4341-8195-56fffbb324a1	790c96a5-265e-4b7d-851e-2d66048654f1	2025-12-29	670425	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
849	640010ce-acd1-45b9-8836-e0136e653179	b0c66bca-2117-4341-8195-56fffbb324a1	790c96a5-265e-4b7d-851e-2d66048654f1	2026-03-29	670425	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
850	0c2290ae-18ef-429d-8368-d0f8c6267a6f	9ab23cd0-d4a9-4b64-83c6-432c39a7c059	786570a6-cd20-4d50-81dc-416893a94483	2025-12-29	1103400	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
851	6c4c61e2-bc9e-471e-8453-b8afda7df75a	9ab23cd0-d4a9-4b64-83c6-432c39a7c059	786570a6-cd20-4d50-81dc-416893a94483	2026-03-29	1103400	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
852	362c2bea-2e5f-4784-8ad6-4fc963290117	1f01767f-055e-430c-8527-5f8c0f9bec0d	81514a9d-b1c3-4756-87a1-37e58afbad68	2025-12-29	1323025	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
853	08e70e73-1663-4a9d-893b-1470f336f850	1f01767f-055e-430c-8527-5f8c0f9bec0d	81514a9d-b1c3-4756-87a1-37e58afbad68	2026-03-29	1323025	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
854	21be5c73-f04f-45a3-8293-54e26d163a0e	ba81a022-39b7-43ac-89a9-57c69507dde6	e1b29ea1-e6f6-43dc-8402-7e97f4a8c0e5	2025-12-29	381775	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
855	889b3ff9-31cf-445b-8c1a-3ee1e11274b3	ba81a022-39b7-43ac-89a9-57c69507dde6	e1b29ea1-e6f6-43dc-8402-7e97f4a8c0e5	2026-03-29	381775	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
856	f2b6df5d-1584-4950-8a87-836fcfc385df	e9df79b7-c4e9-420a-8ea3-649c68f9a45a	24b4191b-9cb3-4968-8973-b69309a18e57	2025-12-29	1454800	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
857	22a04e9f-8ad8-4e37-8114-cb8064bbde4f	e9df79b7-c4e9-420a-8ea3-649c68f9a45a	24b4191b-9cb3-4968-8973-b69309a18e57	2026-03-29	1454800	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
858	149ccad9-3f73-4530-89dc-e9888a34a880	b4d99409-c027-429b-84c0-d6e558f8ceaa	0b8ba8bf-bca2-475a-8d71-25c3670f858d	2025-12-29	1015550	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
859	d0f910e9-ca43-41c4-82f4-71f61978cd30	b4d99409-c027-429b-84c0-d6e558f8ceaa	0b8ba8bf-bca2-475a-8d71-25c3670f858d	2026-03-29	1015550	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
860	835d14c5-7357-4757-8d1e-ed950631b06c	fb248a9c-cd99-4b0d-8b9b-243954c73786	611edc6e-7d25-44e5-8b84-5e39c83ccb1b	2025-12-29	256275	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
861	8417a6bd-9984-4eca-8434-17d0bc18c1b7	fb248a9c-cd99-4b0d-8b9b-243954c73786	611edc6e-7d25-44e5-8b84-5e39c83ccb1b	2026-03-29	256275	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
862	85f2f69e-15d5-4dc7-89c5-0840edfcd3d4	c4390087-d8b6-48b5-8323-83e6ce6f69af	b8b15349-77a4-4cf8-8976-eec7b40b4f7a	2025-12-29	1097125	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
863	41b0cec1-6244-4d90-899f-166c61d1c0a7	c4390087-d8b6-48b5-8323-83e6ce6f69af	b8b15349-77a4-4cf8-8976-eec7b40b4f7a	2026-03-29	1097125	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
864	2d582719-11e9-4835-857a-a1fd7aecae59	0e5ad13e-066e-4ca8-8dc1-57ffa34125a0	d53a033e-bf0b-4b44-84e1-dde80e0e3b0f	2025-12-29	701800	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
865	f6547763-0f03-43e7-8496-288a642d91d4	0e5ad13e-066e-4ca8-8dc1-57ffa34125a0	d53a033e-bf0b-4b44-84e1-dde80e0e3b0f	2026-03-29	701800	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
866	8b2c96d3-81ff-4c66-85a7-df5c2096d144	af421d8e-fde1-4402-8b80-937eaeaa6289	9b4f198a-35bd-465a-88ff-e6beb3fd4217	2025-12-29	1015550	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
867	1f1c4914-8411-4c3b-8edb-2fcb5e19e561	af421d8e-fde1-4402-8b80-937eaeaa6289	9b4f198a-35bd-465a-88ff-e6beb3fd4217	2026-03-29	1015550	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
868	e9254252-af7c-4f0e-8c7c-ba9fc522243d	fdc601f2-1b5b-47a6-8145-db636a5cc3b3	b2f1e494-512b-48fa-8f64-810a58ac5ae3	2025-12-29	864950	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
869	aae713f8-7032-4089-8ac5-2278fab347a9	fdc601f2-1b5b-47a6-8145-db636a5cc3b3	b2f1e494-512b-48fa-8f64-810a58ac5ae3	2026-03-29	864950	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
870	1bbe45cb-17fd-49d5-812a-32cb3a0ed9e1	74b87fa8-49bd-4444-8727-37ec1d09315c	e9d20bfb-c1fe-4eef-8152-531a500685be	2025-12-29	576300	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
871	6a49e12d-4e04-41a8-8d11-534ec48b34b7	74b87fa8-49bd-4444-8727-37ec1d09315c	e9d20bfb-c1fe-4eef-8152-531a500685be	2026-03-29	576300	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
872	a5824a06-5068-4e7d-8d26-ee67984dae5c	3b5122ed-afe4-44f3-8561-0cf51d4822ca	5fc456b1-3816-4668-8cd8-9183295a0aae	2025-12-29	626500	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
873	7ef1e38b-7e67-4e4b-8a02-ee372764420a	3b5122ed-afe4-44f3-8561-0cf51d4822ca	5fc456b1-3816-4668-8cd8-9183295a0aae	2026-03-29	626500	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
874	5125f690-551e-4d47-872a-b2dd630172a4	4000be00-1cba-4092-866d-1bf395598c2b	b50463fe-a9f2-434b-88fa-780ea0a852fc	2025-12-29	1404600	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
875	8e255b40-fbf5-4b25-8c08-48a8e5c9b6e2	4000be00-1cba-4092-866d-1bf395598c2b	b50463fe-a9f2-434b-88fa-780ea0a852fc	2026-03-29	1404600	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
876	944d0de5-fb84-4b72-8243-c3d6d24ea4e0	7a63318a-6ded-4156-8825-45bc2f669374	2155761a-6e85-43a2-8a83-deb7e495aa9f	2025-12-29	883775	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
877	6134d832-9c1f-4405-8961-0c8c8fd011e2	7a63318a-6ded-4156-8825-45bc2f669374	2155761a-6e85-43a2-8a83-deb7e495aa9f	2026-03-29	883775	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
878	edfbca45-7469-4a08-89c7-162951f28c9a	91ed13cc-cceb-49be-8453-d7d7502e4e13	b34c35ed-b921-4420-80cf-b5ccefed8eba	2025-12-29	1392050	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
879	6e31f55b-ffcf-4232-8401-614356298fd4	91ed13cc-cceb-49be-8453-d7d7502e4e13	b34c35ed-b921-4420-80cf-b5ccefed8eba	2026-03-29	1392050	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
880	c5bb45fe-e3d2-4ff1-8be3-303d37067672	06a37ef7-dc1e-463d-8aaa-1a454fa580df	af0ffc8f-fc8b-4237-8593-81df9be93ffc	2025-12-29	287650	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
881	ddb44481-dee0-4434-8c7a-75fabf40e0e0	06a37ef7-dc1e-463d-8aaa-1a454fa580df	af0ffc8f-fc8b-4237-8593-81df9be93ffc	2026-03-29	287650	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
882	e9dfd5e5-0e6b-4089-8737-a344c0480175	d321c592-d31d-4dbb-8b51-9f1eb552fa54	8064641c-1085-48db-8435-acc3e62f2707	2025-12-29	1141050	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
883	9c297ec1-6c8d-40fe-81af-b9a888fa2582	d321c592-d31d-4dbb-8b51-9f1eb552fa54	8064641c-1085-48db-8435-acc3e62f2707	2026-03-29	1141050	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
884	8ed34385-182c-4e3f-8aef-d3c06a495a04	c91806f3-81f1-4607-8f9b-6cdb671d4a0f	cdd815d6-8a97-4e75-83f7-be9ccb01c2c9	2025-12-29	777100	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
885	0020a598-010d-4d79-82f5-a85730a71a09	c91806f3-81f1-4607-8f9b-6cdb671d4a0f	cdd815d6-8a97-4e75-83f7-be9ccb01c2c9	2026-03-29	777100	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
886	54b3807b-682c-4235-8e95-cf1162bb1c92	c5642404-8ac7-406a-8731-0cf0c6d67623	6949c4d8-ec89-42ef-8194-221350eac54d	2025-12-29	1184975	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
887	52735a8c-6981-44e2-82c4-961870aaf055	c5642404-8ac7-406a-8731-0cf0c6d67623	6949c4d8-ec89-42ef-8194-221350eac54d	2026-03-29	1184975	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
888	024f6930-166b-4484-8a83-f1064768c21d	b34207ee-6a12-43a8-8c64-1ee6b20f526b	5f33df77-975b-4a90-8678-87a328448bc4	2025-12-29	1385775	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
889	fedbb540-e0f6-41bb-88b9-b9d51652b8b7	b34207ee-6a12-43a8-8c64-1ee6b20f526b	5f33df77-975b-4a90-8678-87a328448bc4	2026-03-29	1385775	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
890	c53b5db8-20cb-4b03-859c-36a3be5421a8	b188fe4d-9947-4871-867d-e1192113f1fa	8ba16c24-a324-45fc-8a62-3b95f1d905e6	2025-12-29	1435975	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
891	623da2dd-47a2-4f25-87a2-943476618532	b188fe4d-9947-4871-867d-e1192113f1fa	8ba16c24-a324-45fc-8a62-3b95f1d905e6	2026-03-29	1435975	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
892	c84ecb1f-d388-4f35-8c00-1e50443d4d43	ace086d4-58fa-41f1-8988-3e2e88936ccc	6260550f-e799-493a-8172-80c49dc2b2b3	2025-12-29	444525	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
893	6a4edba8-d10d-45f9-8727-e83a42baf8cd	ace086d4-58fa-41f1-8988-3e2e88936ccc	6260550f-e799-493a-8172-80c49dc2b2b3	2026-03-29	444525	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
894	7b275215-9e1f-47c8-87a8-784edbbce156	bfe7307d-2f7a-41b9-8b0e-210e20386117	2b9b333f-f76b-4a6e-8b5e-f0eaa1e793a9	2025-12-29	676700	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
895	272225b5-05a3-4d2f-8577-437c7c74bc61	bfe7307d-2f7a-41b9-8b0e-210e20386117	2b9b333f-f76b-4a6e-8b5e-f0eaa1e793a9	2026-03-29	676700	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
896	91036725-70fe-4db2-8320-144f95b8df0f	2f93b240-afc3-4ee6-8a33-3c611799486d	921029ff-f5bd-4fb8-80a5-3f3e8ece9574	2025-12-29	1197525	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
897	267cdde3-c768-4d1f-8a02-bbad20c1e2d7	2f93b240-afc3-4ee6-8a33-3c611799486d	921029ff-f5bd-4fb8-80a5-3f3e8ece9574	2026-03-29	1197525	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
898	22526503-41c2-4e80-8e82-e4707c021632	3f5c2710-df37-4502-81d2-9b3518982474	d3aae1ab-e9fa-4893-8fc1-386c54a163e5	2025-12-29	1291650	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
899	fff4a5bd-b6c9-459c-8316-a6fb91b44327	3f5c2710-df37-4502-81d2-9b3518982474	d3aae1ab-e9fa-4893-8fc1-386c54a163e5	2026-03-29	1291650	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
900	51b70666-02de-4f5a-8f25-8a5302b1785f	1255de94-b085-4852-86d0-3c0916594ce3	3be65251-1bcd-4629-8226-8a4d18c30f9d	2025-12-29	1197525	GBP	liability	\N	2025-12-31	\N	2025-12-31	0	2026-02-02T08:00:00.000Z	\N	t
901	d1ace83b-cba8-4b9e-8eb2-5b7d720cd441	1255de94-b085-4852-86d0-3c0916594ce3	3be65251-1bcd-4629-8226-8a4d18c30f9d	2026-03-29	1197525	GBP	contingent	A report	\N	\N	\N	1	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_agreement" ("agreement_sk", "agreement_id", "application_id", "state", "offered_at", "accepted_at", "valid_from", "valid_to", "is_current") FROM stdin;
\.

COPY "fct_award_condition" ("award_condition_sk", "award_condition_id", "application_id", "title", "payment_id", "state", "decided_at", "position", "valid_from", "valid_to", "is_current") FROM stdin;
\.

COPY "fct_variation" ("variation_sk", "variation_id", "application_id", "award_before_minor", "award_after_minor", "status", "created_at", "settled_at", "valid_from", "valid_to", "is_current") FROM stdin;
902	1facda66-2ce3-4951-882d-1cdf05366256	c1b14c3b-5fe8-454f-8499-f83d1d6e1a2f	1014550	1024550	applied	2026-02-17T00:00:00.000Z	2026-02-18T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
903	d9a49757-f492-4136-88f1-b764dfe1c2c6	b4d99409-c027-429b-84c0-d6e558f8ceaa	2031100	2041100	applied	2026-02-17T00:00:00.000Z	2026-02-18T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
904	b4411e83-0564-493d-81b2-d93a040feb75	4000be00-1cba-4092-866d-1bf395598c2b	2809200	2819200	applied	2026-02-17T00:00:00.000Z	2026-02-18T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
905	f60b10c0-c0b0-478e-86ea-68f4198cb8f2	b34207ee-6a12-43a8-8c64-1ee6b20f526b	2771550	2781550	applied	2026-02-17T00:00:00.000Z	2026-02-18T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_closeout" ("closeout_sk", "closeout_id", "application_id", "award_minor", "paid_minor", "released_minor", "underspend_minor", "closed_at", "valid_from", "valid_to", "is_current") FROM stdin;
906	f27385a3-aeb4-4c75-8f13-4faee5bb2c07	223943be-c1da-40ca-8ecf-0d1a2bf74181	1516550	1516550	0	12345	2026-05-28T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
907	411b8cae-4ec3-494e-8e0c-65e8b842f762	b0c66bca-2117-4341-8195-56fffbb324a1	1340850	1340850	0	12345	2026-05-28T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
908	957d790b-9216-4ed5-8912-581e18d0d60e	fdc601f2-1b5b-47a6-8145-db636a5cc3b3	1729900	1729900	0	12345	2026-05-28T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
909	e3c0f3ea-771e-44ee-841d-0f2482159f9f	c91806f3-81f1-4607-8f9b-6cdb671d4a0f	1554200	1554200	0	12345	2026-05-28T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
910	b3e2970e-8f65-47d7-82e8-3a9bc4a99461	ace086d4-58fa-41f1-8988-3e2e88936ccc	889050	889050	0	12345	2026-05-28T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
911	c37ca7b7-8b08-48ae-8378-2428ad23ca1c	3f5c2710-df37-4502-81d2-9b3518982474	2583300	2583300	0	12345	2026-05-28T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "dim_form" ("form_sk", "form_id", "title", "respondents", "opens_at", "closes_at", "archived_at", "created_at", "valid_from", "valid_to", "is_current") FROM stdin;
912	eae48d7d-fd96-409f-8223-22fbdb2dae55	Grantee survey	both	\N	\N	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_form_response" ("form_response_sk", "form_response_id", "form_id", "form_sk", "form_version_id", "route", "respondent_person_id", "respondent_person_sk", "submitted_at", "valid_from", "valid_to", "is_current") FROM stdin;
913	a2a05b37-88f7-4155-81db-85de359972b4	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	0d9b0465-09dc-4a07-8784-ed8b0984f64c	signed_in	0f79f63b-7a7d-44f8-8865-9408a328e9a8	49	2026-01-28T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
914	850db5df-73b5-4de6-87ce-cd368309b6fd	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	0d9b0465-09dc-4a07-8784-ed8b0984f64c	anonymous	\N	\N	2026-01-29T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
915	a4ad9cbd-0695-44c9-81e2-d7f745a4f7bd	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	0d9b0465-09dc-4a07-8784-ed8b0984f64c	signed_in	5a3d4695-e0dd-4566-82bb-57e7bf595160	51	2026-01-30T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
916	f84351f2-8578-4c94-85ee-0edd2c1c2ab7	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	0d9b0465-09dc-4a07-8784-ed8b0984f64c	anonymous	\N	\N	2026-01-31T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
917	8495ca89-cf7e-4925-87d5-c28752c0dc76	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	0d9b0465-09dc-4a07-8784-ed8b0984f64c	signed_in	6f4bfd34-61a6-47f7-8a61-db7f5932e56d	53	2026-02-01T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
918	f877cbab-8338-4d26-8621-5af590d0ef34	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	0d9b0465-09dc-4a07-8784-ed8b0984f64c	anonymous	\N	\N	2026-02-02T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
919	68e05510-ac66-4048-81bc-c605bfe42e91	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	0d9b0465-09dc-4a07-8784-ed8b0984f64c	signed_in	2332423c-3431-48a7-81e7-5a9ea0df7829	55	2026-02-03T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
920	25791df2-4765-4a93-8b90-69a2a5b8c2c7	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	0d9b0465-09dc-4a07-8784-ed8b0984f64c	anonymous	\N	\N	2026-02-04T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
921	4c641a3c-a189-47fa-8129-e1043c8d4235	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	0d9b0465-09dc-4a07-8784-ed8b0984f64c	signed_in	be04d2ee-37d9-402a-8a75-d631c0b98a33	57	2026-02-05T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
922	51901113-1bea-42e6-8e23-4d8385a5f014	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	0d9b0465-09dc-4a07-8784-ed8b0984f64c	anonymous	\N	\N	2026-02-06T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
923	34ff0688-7fce-4cd4-8519-a3cc53e1eeab	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	0d9b0465-09dc-4a07-8784-ed8b0984f64c	signed_in	538ba1aa-9b8f-4271-8d00-55be62cc16e7	59	2026-02-07T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
924	e736cbd9-8956-4f83-8ae5-67f3f99b0681	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	0d9b0465-09dc-4a07-8784-ed8b0984f64c	anonymous	\N	\N	2026-02-08T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_form_answer" ("form_answer_sk", "form_answer_id", "response_id", "form_id", "form_sk", "field_id", "question", "classification", "value", "valid_from", "valid_to", "is_current") FROM stdin;
925	a2a05b37-88f7-4155-81db-85de359972b4:easy	a2a05b37-88f7-4155-81db-85de359972b4	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	easy	How easy was it to apply?	internal	1	2026-02-02T08:00:00.000Z	\N	t
926	a2a05b37-88f7-4155-81db-85de359972b4:heard	a2a05b37-88f7-4155-81db-85de359972b4	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	heard	How did you hear of us?	internal	["web","friend"]	2026-02-02T08:00:00.000Z	\N	t
927	850db5df-73b5-4de6-87ce-cd368309b6fd:easy	850db5df-73b5-4de6-87ce-cd368309b6fd	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	easy	How easy was it to apply?	internal	2	2026-02-02T08:00:00.000Z	\N	t
928	850db5df-73b5-4de6-87ce-cd368309b6fd:heard	850db5df-73b5-4de6-87ce-cd368309b6fd	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	heard	How did you hear of us?	internal	["web","friend"]	2026-02-02T08:00:00.000Z	\N	t
929	a4ad9cbd-0695-44c9-81e2-d7f745a4f7bd:easy	a4ad9cbd-0695-44c9-81e2-d7f745a4f7bd	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	easy	How easy was it to apply?	internal	3	2026-02-02T08:00:00.000Z	\N	t
930	a4ad9cbd-0695-44c9-81e2-d7f745a4f7bd:heard	a4ad9cbd-0695-44c9-81e2-d7f745a4f7bd	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	heard	How did you hear of us?	internal	["web","friend"]	2026-02-02T08:00:00.000Z	\N	t
931	f84351f2-8578-4c94-85ee-0edd2c1c2ab7:easy	f84351f2-8578-4c94-85ee-0edd2c1c2ab7	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	easy	How easy was it to apply?	internal	4	2026-02-02T08:00:00.000Z	\N	t
932	f84351f2-8578-4c94-85ee-0edd2c1c2ab7:heard	f84351f2-8578-4c94-85ee-0edd2c1c2ab7	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	heard	How did you hear of us?	internal	["web","friend"]	2026-02-02T08:00:00.000Z	\N	t
933	8495ca89-cf7e-4925-87d5-c28752c0dc76:easy	8495ca89-cf7e-4925-87d5-c28752c0dc76	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	easy	How easy was it to apply?	internal	5	2026-02-02T08:00:00.000Z	\N	t
934	8495ca89-cf7e-4925-87d5-c28752c0dc76:heard	8495ca89-cf7e-4925-87d5-c28752c0dc76	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	heard	How did you hear of us?	internal	["web","friend"]	2026-02-02T08:00:00.000Z	\N	t
935	f877cbab-8338-4d26-8621-5af590d0ef34:easy	f877cbab-8338-4d26-8621-5af590d0ef34	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	easy	How easy was it to apply?	internal	1	2026-02-02T08:00:00.000Z	\N	t
936	f877cbab-8338-4d26-8621-5af590d0ef34:heard	f877cbab-8338-4d26-8621-5af590d0ef34	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	heard	How did you hear of us?	internal	["web","friend"]	2026-02-02T08:00:00.000Z	\N	t
937	68e05510-ac66-4048-81bc-c605bfe42e91:easy	68e05510-ac66-4048-81bc-c605bfe42e91	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	easy	How easy was it to apply?	internal	2	2026-02-02T08:00:00.000Z	\N	t
938	68e05510-ac66-4048-81bc-c605bfe42e91:heard	68e05510-ac66-4048-81bc-c605bfe42e91	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	heard	How did you hear of us?	internal	["web","friend"]	2026-02-02T08:00:00.000Z	\N	t
939	25791df2-4765-4a93-8b90-69a2a5b8c2c7:easy	25791df2-4765-4a93-8b90-69a2a5b8c2c7	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	easy	How easy was it to apply?	internal	3	2026-02-02T08:00:00.000Z	\N	t
940	25791df2-4765-4a93-8b90-69a2a5b8c2c7:heard	25791df2-4765-4a93-8b90-69a2a5b8c2c7	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	heard	How did you hear of us?	internal	["web","friend"]	2026-02-02T08:00:00.000Z	\N	t
941	4c641a3c-a189-47fa-8129-e1043c8d4235:easy	4c641a3c-a189-47fa-8129-e1043c8d4235	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	easy	How easy was it to apply?	internal	4	2026-02-02T08:00:00.000Z	\N	t
942	4c641a3c-a189-47fa-8129-e1043c8d4235:heard	4c641a3c-a189-47fa-8129-e1043c8d4235	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	heard	How did you hear of us?	internal	["web","friend"]	2026-02-02T08:00:00.000Z	\N	t
943	51901113-1bea-42e6-8e23-4d8385a5f014:easy	51901113-1bea-42e6-8e23-4d8385a5f014	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	easy	How easy was it to apply?	internal	5	2026-02-02T08:00:00.000Z	\N	t
944	51901113-1bea-42e6-8e23-4d8385a5f014:heard	51901113-1bea-42e6-8e23-4d8385a5f014	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	heard	How did you hear of us?	internal	["web","friend"]	2026-02-02T08:00:00.000Z	\N	t
945	34ff0688-7fce-4cd4-8519-a3cc53e1eeab:easy	34ff0688-7fce-4cd4-8519-a3cc53e1eeab	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	easy	How easy was it to apply?	internal	1	2026-02-02T08:00:00.000Z	\N	t
946	34ff0688-7fce-4cd4-8519-a3cc53e1eeab:heard	34ff0688-7fce-4cd4-8519-a3cc53e1eeab	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	heard	How did you hear of us?	internal	["web","friend"]	2026-02-02T08:00:00.000Z	\N	t
947	e736cbd9-8956-4f83-8ae5-67f3f99b0681:easy	e736cbd9-8956-4f83-8ae5-67f3f99b0681	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	easy	How easy was it to apply?	internal	2	2026-02-02T08:00:00.000Z	\N	t
948	e736cbd9-8956-4f83-8ae5-67f3f99b0681:heard	e736cbd9-8956-4f83-8ae5-67f3f99b0681	eae48d7d-fd96-409f-8223-22fbdb2dae55	912	heard	How did you hear of us?	internal	["web","friend"]	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "dim_framework" ("framework_sk", "framework_id", "name", "version", "archived_at", "created_at", "valid_from", "valid_to", "is_current") FROM stdin;
949	9f1f8c0c-31e4-479d-8bd7-e85459b74120	Our outcomes	1	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "dim_outcome" ("outcome_sk", "outcome_id", "framework_id", "framework_sk", "name", "position", "valid_from", "valid_to", "is_current") FROM stdin;
950	ab02926c-6422-43ce-8c59-63fc651b29d0	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	People feel less alone	0	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "dim_indicator" ("indicator_sk", "indicator_id", "framework_id", "framework_sk", "outcome_id", "outcome_sk", "name", "unit", "unit_label", "direction", "aggregation", "position", "valid_from", "valid_to", "is_current") FROM stdin;
951	f4b8c18c-cc3d-4029-8a8f-35b8b06b2940	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	ab02926c-6422-43ce-8c59-63fc651b29d0	950	People helped	people	\N	increase	sum	0	2026-02-02T08:00:00.000Z	\N	t
952	cec9b242-b0f2-4de7-8da3-973ad5e5aff2	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	ab02926c-6422-43ce-8c59-63fc651b29d0	950	Money raised	money	\N	increase	sum	1	2026-02-02T08:00:00.000Z	\N	t
953	83edd8b1-bd4d-4fa7-8873-5d3e156e6a40	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	ab02926c-6422-43ce-8c59-63fc651b29d0	950	Home visits	count	home visits	increase	average	2	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_target" ("target_sk", "target_id", "framework_id", "framework_sk", "indicator_id", "indicator_sk", "programme_id", "programme_sk", "period_start", "period_end", "baseline", "target", "valid_from", "valid_to", "is_current") FROM stdin;
954	4587e056-2948-4dd3-8da5-8a4d89994f94	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	f4b8c18c-cc3d-4029-8a8f-35b8b06b2940	951	\N	\N	2025-04-01	2026-03-31	\N	40	2026-02-02T08:00:00.000Z	\N	t
955	17d3e2de-59e4-40af-8940-3ce4de306685	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	cec9b242-b0f2-4de7-8da3-973ad5e5aff2	952	\N	\N	2025-04-01	2026-03-31	\N	1000000	2026-02-02T08:00:00.000Z	\N	t
956	519f5086-afab-4045-8d09-2d67a3104842	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	83edd8b1-bd4d-4fa7-8873-5d3e156e6a40	953	\N	\N	2025-04-01	2026-03-31	\N	40	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_result" ("result_sk", "result_id", "framework_id", "framework_sk", "indicator_id", "indicator_sk", "programme_id", "programme_sk", "application_id", "period_start", "period_end", "value", "source", "recorded_at", "valid_from", "valid_to", "is_current") FROM stdin;
957	ef0cd6ee-3edf-4a1a-8960-24673be3a855	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	f4b8c18c-cc3d-4029-8a8f-35b8b06b2940	951	\N	\N	\N	2025-10-01	2025-12-31	0.25	manual	2026-01-18T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
958	2d16eef5-42be-4658-859e-2474375c483c	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	cec9b242-b0f2-4de7-8da3-973ad5e5aff2	952	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	\N	2025-10-01	2025-12-31	250001	manual	2026-01-19T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
959	a8eb873c-f75b-4d21-87bd-7a824f6a1be8	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	83edd8b1-bd4d-4fa7-8873-5d3e156e6a40	953	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	\N	2025-10-01	2025-12-31	2.25	manual	2026-01-20T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
960	d6119f1e-abc9-4f12-84cc-7b90a6e96cb9	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	f4b8c18c-cc3d-4029-8a8f-35b8b06b2940	951	4e37667d-a32f-4337-892c-95227a8efbf3	109	\N	2025-10-01	2025-12-31	3.25	manual	2026-01-21T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
961	f5dc11f6-a72c-48b7-89b1-5842de9fe4bb	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	cec9b242-b0f2-4de7-8da3-973ad5e5aff2	952	\N	\N	\N	2025-10-01	2025-12-31	250004	manual	2026-01-22T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
962	26180aca-e9eb-40bd-8708-008b907937b4	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	83edd8b1-bd4d-4fa7-8873-5d3e156e6a40	953	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	\N	2025-10-01	2025-12-31	5.25	manual	2026-01-23T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
963	b4fb3485-7033-4ccb-8119-40b40b37362a	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	f4b8c18c-cc3d-4029-8a8f-35b8b06b2940	951	4e37667d-a32f-4337-892c-95227a8efbf3	109	\N	2025-10-01	2025-12-31	6.25	manual	2026-01-24T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
964	b244145f-c26d-4d98-8e3f-f673f34a4911	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	cec9b242-b0f2-4de7-8da3-973ad5e5aff2	952	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	\N	2025-10-01	2025-12-31	250007	manual	2026-01-25T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
965	7649e551-0fd5-45ed-878f-af112a616ce9	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	83edd8b1-bd4d-4fa7-8873-5d3e156e6a40	953	\N	\N	\N	2025-10-01	2025-12-31	8.25	manual	2026-01-26T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
966	b0256181-a374-4df3-84da-7949fb9e5b0f	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	f4b8c18c-cc3d-4029-8a8f-35b8b06b2940	951	4e37667d-a32f-4337-892c-95227a8efbf3	109	\N	2025-10-01	2025-12-31	9.25	manual	2026-01-27T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
967	71d5f4c8-7838-447b-8d87-11e0592adb8f	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	cec9b242-b0f2-4de7-8da3-973ad5e5aff2	952	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	\N	2025-10-01	2025-12-31	250010	manual	2026-01-28T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
968	e9e98a35-c625-4028-8e2b-fcec78344209	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	83edd8b1-bd4d-4fa7-8873-5d3e156e6a40	953	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	\N	2025-10-01	2025-12-31	11.25	manual	2026-01-29T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
969	f5521b61-e143-464b-8dfa-ef6fcead11c2	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	f4b8c18c-cc3d-4029-8a8f-35b8b06b2940	951	\N	\N	\N	2025-10-01	2025-12-31	12.25	manual	2026-01-30T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
970	9ea557f0-b57b-4f96-863d-e62396f7a0fc	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	cec9b242-b0f2-4de7-8da3-973ad5e5aff2	952	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	\N	2025-10-01	2025-12-31	250013	manual	2026-01-31T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
971	715e93c5-9747-4b93-85db-708ce8af4264	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	83edd8b1-bd4d-4fa7-8873-5d3e156e6a40	953	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	\N	2025-10-01	2025-12-31	14.25	manual	2026-02-01T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
972	04903125-8141-4a5a-8d5b-4ace7016e6b8	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	f4b8c18c-cc3d-4029-8a8f-35b8b06b2940	951	4e37667d-a32f-4337-892c-95227a8efbf3	109	\N	2025-10-01	2025-12-31	15.25	manual	2026-02-02T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
973	24be7ebd-570c-4a56-864b-513fa994eee0	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	cec9b242-b0f2-4de7-8da3-973ad5e5aff2	952	\N	\N	\N	2025-10-01	2025-12-31	250016	manual	2026-02-03T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
974	2bdf3798-f11c-43f9-821a-383491f26151	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	83edd8b1-bd4d-4fa7-8873-5d3e156e6a40	953	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	\N	2025-10-01	2025-12-31	17.25	manual	2026-02-04T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
975	782f2e9b-6a76-4732-8e1e-6c9846146f71	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	f4b8c18c-cc3d-4029-8a8f-35b8b06b2940	951	4e37667d-a32f-4337-892c-95227a8efbf3	109	\N	2025-10-01	2025-12-31	18.25	manual	2026-02-05T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
976	1e9c02ca-5a8a-4efb-835f-6aa03257d485	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	cec9b242-b0f2-4de7-8da3-973ad5e5aff2	952	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	\N	2025-10-01	2025-12-31	250019	manual	2026-02-06T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
977	23f8042e-80d1-419e-85bf-5500dd138a69	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	83edd8b1-bd4d-4fa7-8873-5d3e156e6a40	953	\N	\N	\N	2025-10-01	2025-12-31	20.25	manual	2026-02-07T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
978	d865b1b2-adca-4e1c-81ce-146df84d9847	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	f4b8c18c-cc3d-4029-8a8f-35b8b06b2940	951	4e37667d-a32f-4337-892c-95227a8efbf3	109	\N	2025-10-01	2025-12-31	21.25	manual	2026-02-08T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
979	2220892b-9e5e-4cd9-8ba4-3d767921d619	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	cec9b242-b0f2-4de7-8da3-973ad5e5aff2	952	a3bb1d33-1cb1-46f0-8746-89e0b07bcd2b	110	\N	2025-10-01	2025-12-31	250022	manual	2026-02-09T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
980	a5b30afc-2db6-48b2-8de7-dc37f0c640bc	9f1f8c0c-31e4-479d-8bd7-e85459b74120	949	83edd8b1-bd4d-4fa7-8873-5d3e156e6a40	953	3b13ae89-a08b-4d9a-8e54-d1047fc01eb5	111	\N	2025-10-01	2025-12-31	23.25	manual	2026-02-10T00:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_payment" ("payment_sk", "payment_id", "payee_party_id", "source_module", "source_kind", "source_id", "amount_minor", "currency", "due_on", "status", "requested_at", "paid_on", "cancelled_at", "valid_from", "valid_to", "is_current") FROM stdin;
981	483977ed-e5c9-4f1b-8ec1-0cf19e9eceee	4bd69bc5-e598-4b76-8396-8d373542fbae	grants	instalment	632a8fda-bfed-49f1-8df0-3b224b4863e5	670425	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
982	533d3365-eb02-4e9a-848c-2c1e668fd677	d0fae1cf-6c0b-4437-8df1-1e83d6f8dd4c	grants	instalment	10a594b8-cdab-4e3e-8d17-a4174098ccff	984175	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
983	de977f20-520c-4b25-8760-1fdb57bb9c0d	647a1ac4-0c07-45e8-87d4-768b1473eb9d	grants	instalment	7738601f-ade6-42a0-8e46-6bc410c1a1c4	551200	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
984	7652d621-22d2-45a8-835a-011f88293f67	ced64280-2dec-46e7-82a6-2ec0211be0c2	grants	instalment	ba87e736-cb63-4b2a-86c1-8cc4645c9fe2	1366950	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
985	7832c807-cd63-400c-8201-d785a60c210a	6a52a139-5236-4172-8caa-a6c0537fe2b4	grants	instalment	3d846c08-4916-485c-8f00-ceae5a8d2334	507275	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
986	213bd41c-7d52-405f-82db-5dcf9ebc37d9	c6ee5d8a-b5f6-452e-8f36-0935157d22c1	grants	instalment	c4673b7b-c21d-42f7-879a-1effb0df7a17	1360675	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
987	f997609b-3525-4307-84b7-1f98d1e09a01	967447f6-f454-41fc-8eea-466d06789ff0	grants	instalment	17306c83-429e-4816-821c-79dbd04b477b	758275	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
988	ee663745-a88f-49de-8660-41d1a2bb6145	96427815-249d-453e-8786-53b252d633a3	grants	instalment	f99441d6-039e-49fd-8794-e422ff24592a	1184975	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
989	3ea6f400-f40c-480c-8bfd-515a8a3dda28	d5ff84cf-9439-48e9-8d01-c3a54180bc50	grants	instalment	0f1d68bf-05f7-4220-8541-dd77cde2bfa3	275100	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
990	bcf9c28b-c686-49a9-825a-4aba23359a88	a34ea533-ba2c-455d-8064-365f2b6b3dfb	grants	instalment	3f3fb47b-9880-4a63-84fa-eceecf5a52fb	406875	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
991	acd6c62e-e227-4b74-8de8-b74abe4b7219	36aec31b-0460-4a68-863e-8ebdc6a0df10	grants	instalment	9846eb65-73cc-4607-8602-5e719be2deab	1379500	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
992	991cc115-9c2e-4bfe-8110-7b82150e5a90	680b6307-e987-4d3b-8ca4-19edb157e197	grants	instalment	7b14330b-267c-445a-8db2-ba673b4d5402	670425	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
993	354a15dd-043a-4795-81bf-e184f160db41	b34ebf41-d10c-484a-89fb-75c40ee49b96	grants	instalment	0c2290ae-18ef-429d-8368-d0f8c6267a6f	1103400	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
994	443baa57-e6bc-4097-8257-4b4f5b99eab1	253fcd3e-e989-4acf-8b34-2c4c50fc6c80	grants	instalment	362c2bea-2e5f-4784-8ad6-4fc963290117	1323025	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
995	c97e4333-a74f-40ae-87b0-c3555b85aedc	9aef64a4-197b-42e1-8784-a4258df5c1cf	grants	instalment	21be5c73-f04f-45a3-8293-54e26d163a0e	381775	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
996	b3fda8ea-3f6e-4be9-8496-a2c626570e1f	e1baac83-0ef3-4b5c-8079-39f6b941e11a	grants	instalment	f2b6df5d-1584-4950-8a87-836fcfc385df	1454800	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
997	02382f5c-e8fc-492e-8c52-df82db7fefa0	32051833-e1a2-4b40-8a2f-7ea6d89ef060	grants	instalment	149ccad9-3f73-4530-89dc-e9888a34a880	1015550	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
998	305fe306-bb8d-4aef-814d-13a04212591a	4bd69bc5-e598-4b76-8396-8d373542fbae	grants	instalment	835d14c5-7357-4757-8d1e-ed950631b06c	256275	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
999	179ca4b7-6964-4b0a-84d5-0d2c1605dbee	d0fae1cf-6c0b-4437-8df1-1e83d6f8dd4c	grants	instalment	85f2f69e-15d5-4dc7-89c5-0840edfcd3d4	1097125	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1000	1ae23c50-829b-40b6-8f93-bdc0772d7409	647a1ac4-0c07-45e8-87d4-768b1473eb9d	grants	instalment	2d582719-11e9-4835-857a-a1fd7aecae59	701800	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1001	bd082cc3-d7ac-495d-8a8e-394edd33b458	67762c58-4d43-406e-8802-30d0572c0956	grants	instalment	8b2c96d3-81ff-4c66-85a7-df5c2096d144	1015550	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1002	fd618136-95e1-47d2-8ead-d46b2ab5c774	a0e09a17-67cf-43c0-86a9-b858031587e7	grants	instalment	e9254252-af7c-4f0e-8c7c-ba9fc522243d	864950	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1003	72c85cee-a34c-4ed6-8c45-f31761d7a96a	6a52a139-5236-4172-8caa-a6c0537fe2b4	grants	instalment	1bbe45cb-17fd-49d5-812a-32cb3a0ed9e1	576300	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1004	6890f49b-5cea-4cc0-8ffb-9fcf11853291	c415cff8-13a9-4b1a-8ff2-60303533c9df	grants	instalment	a5824a06-5068-4e7d-8d26-ee67984dae5c	626500	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1005	c0707a70-9bbe-4611-8b5f-00a052bb7020	73032af2-9a1b-4d59-83f7-400c573c0cfc	grants	instalment	5125f690-551e-4d47-872a-b2dd630172a4	1404600	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1006	c1a2139e-b66f-4d37-8c8f-3696f1ef988e	96427815-249d-453e-8786-53b252d633a3	grants	instalment	944d0de5-fb84-4b72-8243-c3d6d24ea4e0	883775	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1007	ac087483-d9e2-4f4a-8bb3-f0a68093b70e	0fc9ae36-53b9-4f08-8b9d-a7c561c676cf	grants	instalment	edfbca45-7469-4a08-89c7-162951f28c9a	1392050	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1008	bf8995f9-251d-4186-88e6-4a0deeae34dd	6016a458-e02a-4307-886b-7d4707973c2f	grants	instalment	c5bb45fe-e3d2-4ff1-8be3-303d37067672	287650	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1009	694b0554-24d1-439e-85d4-fca17e40d565	f1b240ba-5c9e-4b8d-8cc4-465156bbacb8	grants	instalment	e9dfd5e5-0e6b-4089-8737-a344c0480175	1141050	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1010	ec21d827-18ff-45d7-82e7-6acba29bfc1d	4665081c-f8c2-4ba9-843e-dfeb9b39721e	grants	instalment	8ed34385-182c-4e3f-8aef-d3c06a495a04	777100	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1011	aa4551a1-4982-458b-8d65-645a7bcfcabf	b1186166-cf19-4909-865d-3b8b86cf288b	grants	instalment	54b3807b-682c-4235-8e95-cf1162bb1c92	1184975	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1012	f8818d89-905d-4c45-8cfa-57b881ad18ea	3ea8fdc3-e5dc-4eb1-82bf-37f6f6eebcfb	grants	instalment	024f6930-166b-4484-8a83-f1064768c21d	1385775	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1013	bde32a3e-81c5-4a4e-8be1-74959118c822	680b6307-e987-4d3b-8ca4-19edb157e197	grants	instalment	c53b5db8-20cb-4b03-859c-36a3be5421a8	1435975	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1014	67fd0e22-87ae-40c9-8e74-736f6444ca0e	e81043d8-831b-477f-8c87-e78bd97c8183	grants	instalment	c84ecb1f-d388-4f35-8c00-1e50443d4d43	444525	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1015	9949fc51-cecb-4417-86f4-4570d5a5b18c	2c6fe48c-c5f8-4214-87d7-20aad090f0a1	grants	instalment	7b275215-9e1f-47c8-87a8-784edbbce156	676700	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1016	28a6b538-c75f-452e-868f-5e85524179ed	04852d9b-1f59-48a7-8b30-d701df624a94	grants	instalment	91036725-70fe-4db2-8320-144f95b8df0f	1197525	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1017	c3de5e2d-ab7a-4c98-82a4-8077a7c98d53	9aef64a4-197b-42e1-8784-a4258df5c1cf	grants	instalment	22526503-41c2-4e80-8e82-e4707c021632	1291650	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
1018	da244bd1-4662-4264-8ac9-10df0d537fde	e1baac83-0ef3-4b5c-8079-39f6b941e11a	grants	instalment	51b70666-02de-4f5a-8f25-8a5302b1785f	1197525	GBP	2025-12-29	paid	2025-12-30T00:00:00.000Z	2025-12-31	\N	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "fct_payment_run" ("payment_run_sk", "payment_run_id", "status", "created_at", "submitted_at", "released_at", "paid_on", "cancelled_at", "valid_from", "valid_to", "is_current") FROM stdin;
\.

COPY "brg_payment_run_item" ("payment_run_item_sk", "payment_run_item_id", "run_id", "payment_id", "amount_minor", "currency", "valid_from", "valid_to", "is_current") FROM stdin;
\.

COPY "dim_board" ("board_sk", "board_id", "name", "kind", "parent_id", "quorum", "archived_at", "created_at", "valid_from", "valid_to", "is_current") FROM stdin;
1019	54c9bbd5-c946-4449-8b27-eb30a2a0d18e	Trustees	board	\N	3	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
1020	bfbe7afd-317c-4612-81be-06a34d3ee888	Grants committee	committee	54c9bbd5-c946-4449-8b27-eb30a2a0d18e	3	\N	2025-04-07T09:00:00.000Z	2026-02-02T08:00:00.000Z	\N	t
\.

COPY "brg_seat" ("seat_sk", "seat_id", "board_id", "board_sk", "person_id", "person_sk", "role", "started_on", "ended_on", "term_ends_on", "valid_from", "valid_to", "is_current") FROM stdin;
\.

COPY "fct_meeting" ("meeting_sk", "meeting_id", "board_id", "board_sk", "title", "held_on", "status", "minutes_approved_at", "valid_from", "valid_to", "is_current") FROM stdin;
\.

COPY "fct_attendance" ("attendance_sk", "attendance_id", "meeting_id", "board_id", "board_sk", "held_on", "person_id", "person_sk", "status", "valid_from", "valid_to", "is_current") FROM stdin;
\.

COPY "fct_decision" ("decision_sk", "decision_id", "board_id", "board_sk", "meeting_id", "title", "outcome", "decided_on", "votes_for", "votes_against", "votes_abstained", "valid_from", "valid_to", "is_current") FROM stdin;
\.

COPY "fct_vote" ("vote_sk", "vote_id", "decision_id", "board_id", "board_sk", "decided_on", "person_id", "person_sk", "choice", "valid_from", "valid_to", "is_current") FROM stdin;
\.

COPY "brg_decision_organisation" ("decision_organisation_sk", "decision_organisation_id", "decision_id", "organisation_id", "organisation_sk", "valid_from", "valid_to", "is_current") FROM stdin;
\.

COPY "dim_delegation_rule" ("delegation_rule_sk", "delegation_rule_id", "duty", "action", "ceiling_minor", "currency", "approvers", "holder_kind", "holder_role", "holder_team_id", "holder_board_id", "holder_board_sk", "ends_on", "valid_from", "valid_to", "is_current") FROM stdin;
\.

CREATE VIEW "dim_organisation_current" AS SELECT * FROM "dim_organisation" WHERE "is_current";
CREATE VIEW "brg_organisation_identifier_current" AS SELECT * FROM "brg_organisation_identifier" WHERE "is_current";
CREATE VIEW "brg_organisation_field_current" AS SELECT * FROM "brg_organisation_field" WHERE "is_current";
CREATE VIEW "dim_person_current" AS SELECT * FROM "dim_person" WHERE "is_current";
CREATE VIEW "dim_programme_current" AS SELECT * FROM "dim_programme" WHERE "is_current";
CREATE VIEW "fct_commitment_current" AS SELECT * FROM "fct_commitment" WHERE "is_current";
CREATE VIEW "dim_round_current" AS SELECT * FROM "dim_round" WHERE "is_current";
CREATE VIEW "fct_application_current" AS SELECT * FROM "fct_application" WHERE "is_current";
CREATE VIEW "fct_score_current" AS SELECT * FROM "fct_score" WHERE "is_current";
CREATE VIEW "brg_application_country_current" AS SELECT * FROM "brg_application_country" WHERE "is_current";
CREATE VIEW "brg_application_field_current" AS SELECT * FROM "brg_application_field" WHERE "is_current";
CREATE VIEW "fct_budget_line_current" AS SELECT * FROM "fct_budget_line" WHERE "is_current";
CREATE VIEW "fct_instalment_current" AS SELECT * FROM "fct_instalment" WHERE "is_current";
CREATE VIEW "fct_agreement_current" AS SELECT * FROM "fct_agreement" WHERE "is_current";
CREATE VIEW "fct_award_condition_current" AS SELECT * FROM "fct_award_condition" WHERE "is_current";
CREATE VIEW "fct_variation_current" AS SELECT * FROM "fct_variation" WHERE "is_current";
CREATE VIEW "fct_closeout_current" AS SELECT * FROM "fct_closeout" WHERE "is_current";
CREATE VIEW "dim_form_current" AS SELECT * FROM "dim_form" WHERE "is_current";
CREATE VIEW "fct_form_response_current" AS SELECT * FROM "fct_form_response" WHERE "is_current";
CREATE VIEW "fct_form_answer_current" AS SELECT * FROM "fct_form_answer" WHERE "is_current";
CREATE VIEW "dim_framework_current" AS SELECT * FROM "dim_framework" WHERE "is_current";
CREATE VIEW "dim_outcome_current" AS SELECT * FROM "dim_outcome" WHERE "is_current";
CREATE VIEW "dim_indicator_current" AS SELECT * FROM "dim_indicator" WHERE "is_current";
CREATE VIEW "fct_target_current" AS SELECT * FROM "fct_target" WHERE "is_current";
CREATE VIEW "fct_result_current" AS SELECT * FROM "fct_result" WHERE "is_current";
CREATE VIEW "fct_payment_current" AS SELECT * FROM "fct_payment" WHERE "is_current";
CREATE VIEW "fct_payment_run_current" AS SELECT * FROM "fct_payment_run" WHERE "is_current";
CREATE VIEW "brg_payment_run_item_current" AS SELECT * FROM "brg_payment_run_item" WHERE "is_current";
CREATE VIEW "dim_board_current" AS SELECT * FROM "dim_board" WHERE "is_current";
CREATE VIEW "brg_seat_current" AS SELECT * FROM "brg_seat" WHERE "is_current";
CREATE VIEW "fct_meeting_current" AS SELECT * FROM "fct_meeting" WHERE "is_current";
CREATE VIEW "fct_attendance_current" AS SELECT * FROM "fct_attendance" WHERE "is_current";
CREATE VIEW "fct_decision_current" AS SELECT * FROM "fct_decision" WHERE "is_current";
CREATE VIEW "fct_vote_current" AS SELECT * FROM "fct_vote" WHERE "is_current";
CREATE VIEW "brg_decision_organisation_current" AS SELECT * FROM "brg_decision_organisation" WHERE "is_current";
CREATE VIEW "dim_delegation_rule_current" AS SELECT * FROM "dim_delegation_rule" WHERE "is_current";

COMMIT;
