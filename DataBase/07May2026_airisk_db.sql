--
-- PostgreSQL database dump
--

\restrict gOPSeUetwUWQCCrWwDpnPa3mKvUprvs3Ofwt5u57B22XBnavlnzwjze5xdh5Yx5

-- Dumped from database version 17.8
-- Dumped by pg_dump version 17.8

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: aiid_jobs; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.aiid_jobs (
    id integer NOT NULL,
    url character varying,
    status character varying,
    tries integer,
    last_error text,
    batch character varying,
    kind character varying,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    started_at timestamp without time zone,
    completed_at timestamp without time zone,
    source character varying,
    aiid_context json,
    model_name character varying
);


ALTER TABLE public.aiid_jobs OWNER TO postgres;

--
-- Name: aiid_jobs_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.aiid_jobs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.aiid_jobs_id_seq OWNER TO postgres;

--
-- Name: aiid_jobs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.aiid_jobs_id_seq OWNED BY public.aiid_jobs.id;


--
-- Name: articles; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.articles (
    id integer NOT NULL,
    url character varying,
    title character varying,
    raw_text text,
    sha256 character varying,
    created_at timestamp without time zone
);


ALTER TABLE public.articles OWNER TO postgres;

--
-- Name: articles_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.articles_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.articles_id_seq OWNER TO postgres;

--
-- Name: articles_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.articles_id_seq OWNED BY public.articles.id;


--
-- Name: controls; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.controls (
    id integer NOT NULL,
    extraction_id integer,
    control_ref character varying,
    name character varying,
    why text,
    score double precision
);


ALTER TABLE public.controls OWNER TO postgres;

--
-- Name: controls_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.controls_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.controls_id_seq OWNER TO postgres;

--
-- Name: controls_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.controls_id_seq OWNED BY public.controls.id;


--
-- Name: extraction_tags; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.extraction_tags (
    extraction_risk_id integer NOT NULL,
    tag_id integer NOT NULL
);


ALTER TABLE public.extraction_tags OWNER TO postgres;

--
-- Name: extractions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.extractions (
    id integer NOT NULL,
    article_id integer,
    risk_id integer,
    created_at timestamp without time zone,
    evidence_verified boolean,
    evidence_repair character varying(64)
);


ALTER TABLE public.extractions OWNER TO postgres;

--
-- Name: extractions_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.extractions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.extractions_id_seq OWNER TO postgres;

--
-- Name: extractions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.extractions_id_seq OWNED BY public.extractions.id;


--
-- Name: feedback_samples; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.feedback_samples (
    id integer NOT NULL,
    source_text_snippet text,
    source_domain character varying,
    llm_output_json json,
    llm_model_name character varying,
    llm_score double precision,
    verified_output_json json,
    verdict character varying,
    correction_type character varying,
    quality_tier character varying,
    sample_status character varying NOT NULL,
    created_at timestamp without time zone NOT NULL
);


ALTER TABLE public.feedback_samples OWNER TO postgres;

--
-- Name: feedback_samples_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.feedback_samples_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.feedback_samples_id_seq OWNER TO postgres;

--
-- Name: feedback_samples_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.feedback_samples_id_seq OWNED BY public.feedback_samples.id;


--
-- Name: jobs; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.jobs (
    id integer NOT NULL,
    url character varying,
    status character varying,
    tries integer,
    last_error text,
    batch character varying,
    kind character varying,
    created_at timestamp without time zone,
    updated_at timestamp without time zone,
    started_at timestamp without time zone,
    completed_at timestamp without time zone,
    source character varying,
    aiid_context json
);


ALTER TABLE public.jobs OWNER TO postgres;

--
-- Name: jobs_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.jobs_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.jobs_id_seq OWNER TO postgres;

--
-- Name: jobs_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.jobs_id_seq OWNED BY public.jobs.id;


--
-- Name: prompt_versions; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.prompt_versions (
    id integer NOT NULL,
    version_tag character varying NOT NULL,
    content text NOT NULL,
    rationale text,
    based_on_sample_ids json,
    is_active boolean NOT NULL,
    created_at timestamp without time zone NOT NULL
);


ALTER TABLE public.prompt_versions OWNER TO postgres;

--
-- Name: prompt_versions_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.prompt_versions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.prompt_versions_id_seq OWNER TO postgres;

--
-- Name: prompt_versions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.prompt_versions_id_seq OWNED BY public.prompt_versions.id;


--
-- Name: risk_reviews; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.risk_reviews (
    id integer NOT NULL,
    risk_id integer NOT NULL,
    verdict character varying NOT NULL,
    confidence character varying,
    reviewer_role character varying,
    corrected_risk_title text,
    corrected_primary_risk character varying,
    corrected_secondary_risks json,
    corrected_domains json,
    corrected_description text,
    correction_type character varying,
    correction_notes text,
    model_name character varying,
    model_score double precision,
    created_at timestamp without time zone NOT NULL
);


ALTER TABLE public.risk_reviews OWNER TO postgres;

--
-- Name: risk_reviews_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.risk_reviews_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.risk_reviews_id_seq OWNER TO postgres;

--
-- Name: risk_reviews_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.risk_reviews_id_seq OWNED BY public.risk_reviews.id;


--
-- Name: risk_tags; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.risk_tags (
    risk_id integer NOT NULL,
    tag_id integer NOT NULL
);


ALTER TABLE public.risk_tags OWNER TO postgres;

--
-- Name: risks; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.risks (
    risk_id integer NOT NULL,
    risk_title character varying,
    domains character varying,
    description text,
    attack_vector text,
    observable_indicators text,
    data_to_identify_risk text,
    evidence_sources text,
    intent character varying,
    timing character varying,
    risk_type_detected character varying,
    primary_risk character varying,
    secondary_risks text,
    sector character varying,
    industry character varying,
    analysis_json json,
    justification json,
    total_accuracy_score double precision,
    context_clarity_score double precision,
    keyword_score double precision,
    tagging_accuracy_score double precision,
    evidence_strength_score double precision,
    model_confidence_level character varying,
    model_name character varying,
    review_status character varying,
    created_at timestamp without time zone
);


ALTER TABLE public.risks OWNER TO postgres;

--
-- Name: risks_risk_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.risks_risk_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.risks_risk_id_seq OWNER TO postgres;

--
-- Name: risks_risk_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.risks_risk_id_seq OWNED BY public.risks.risk_id;


--
-- Name: tags; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.tags (
    id integer NOT NULL,
    name character varying,
    namespace character varying
);


ALTER TABLE public.tags OWNER TO postgres;

--
-- Name: tags_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.tags_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.tags_id_seq OWNER TO postgres;

--
-- Name: tags_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.tags_id_seq OWNED BY public.tags.id;


--
-- Name: users; Type: TABLE; Schema: public; Owner: postgres
--

CREATE TABLE public.users (
    id integer NOT NULL,
    email character varying NOT NULL,
    password character varying NOT NULL,
    created_at timestamp without time zone NOT NULL
);


ALTER TABLE public.users OWNER TO postgres;

--
-- Name: users_id_seq; Type: SEQUENCE; Schema: public; Owner: postgres
--

CREATE SEQUENCE public.users_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.users_id_seq OWNER TO postgres;

--
-- Name: users_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: postgres
--

ALTER SEQUENCE public.users_id_seq OWNED BY public.users.id;


--
-- Name: aiid_jobs id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aiid_jobs ALTER COLUMN id SET DEFAULT nextval('public.aiid_jobs_id_seq'::regclass);


--
-- Name: articles id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.articles ALTER COLUMN id SET DEFAULT nextval('public.articles_id_seq'::regclass);


--
-- Name: controls id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.controls ALTER COLUMN id SET DEFAULT nextval('public.controls_id_seq'::regclass);


--
-- Name: extractions id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.extractions ALTER COLUMN id SET DEFAULT nextval('public.extractions_id_seq'::regclass);


--
-- Name: feedback_samples id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.feedback_samples ALTER COLUMN id SET DEFAULT nextval('public.feedback_samples_id_seq'::regclass);


--
-- Name: jobs id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.jobs ALTER COLUMN id SET DEFAULT nextval('public.jobs_id_seq'::regclass);


--
-- Name: prompt_versions id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.prompt_versions ALTER COLUMN id SET DEFAULT nextval('public.prompt_versions_id_seq'::regclass);


--
-- Name: risk_reviews id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.risk_reviews ALTER COLUMN id SET DEFAULT nextval('public.risk_reviews_id_seq'::regclass);


--
-- Name: risks risk_id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.risks ALTER COLUMN risk_id SET DEFAULT nextval('public.risks_risk_id_seq'::regclass);


--
-- Name: tags id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.tags ALTER COLUMN id SET DEFAULT nextval('public.tags_id_seq'::regclass);


--
-- Name: users id; Type: DEFAULT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users ALTER COLUMN id SET DEFAULT nextval('public.users_id_seq'::regclass);


--
-- Data for Name: aiid_jobs; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.aiid_jobs (id, url, status, tries, last_error, batch, kind, created_at, updated_at, started_at, completed_at, source, aiid_context, model_name) FROM stdin;
\.


--
-- Data for Name: articles; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.articles (id, url, title, raw_text, sha256, created_at) FROM stdin;
\.


--
-- Data for Name: controls; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.controls (id, extraction_id, control_ref, name, why, score) FROM stdin;
\.


--
-- Data for Name: extraction_tags; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.extraction_tags (extraction_risk_id, tag_id) FROM stdin;
\.


--
-- Data for Name: extractions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.extractions (id, article_id, risk_id, created_at, evidence_verified, evidence_repair) FROM stdin;
\.


--
-- Data for Name: feedback_samples; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.feedback_samples (id, source_text_snippet, source_domain, llm_output_json, llm_model_name, llm_score, verified_output_json, verdict, correction_type, quality_tier, sample_status, created_at) FROM stdin;
\.


--
-- Data for Name: jobs; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.jobs (id, url, status, tries, last_error, batch, kind, created_at, updated_at, started_at, completed_at, source, aiid_context) FROM stdin;
3	http://localhost:5175/admin	skipped	1	fetch failed or soft-404	\N	ingest	2026-05-05 13:35:15.007451	2026-05-07 06:25:06.367771	2026-05-07 06:25:02.739166	2026-05-07 06:25:06.367771	manual	null
\.


--
-- Data for Name: prompt_versions; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.prompt_versions (id, version_tag, content, rationale, based_on_sample_ids, is_active, created_at) FROM stdin;
\.


--
-- Data for Name: risk_reviews; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.risk_reviews (id, risk_id, verdict, confidence, reviewer_role, corrected_risk_title, corrected_primary_risk, corrected_secondary_risks, corrected_domains, corrected_description, correction_type, correction_notes, model_name, model_score, created_at) FROM stdin;
\.


--
-- Data for Name: risk_tags; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.risk_tags (risk_id, tag_id) FROM stdin;
\.


--
-- Data for Name: risks; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.risks (risk_id, risk_title, domains, description, attack_vector, observable_indicators, data_to_identify_risk, evidence_sources, intent, timing, risk_type_detected, primary_risk, secondary_risks, sector, industry, analysis_json, justification, total_accuracy_score, context_clarity_score, keyword_score, tagging_accuracy_score, evidence_strength_score, model_confidence_level, model_name, review_status, created_at) FROM stdin;
\.


--
-- Data for Name: tags; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.tags (id, name, namespace) FROM stdin;
\.


--
-- Data for Name: users; Type: TABLE DATA; Schema: public; Owner: postgres
--

COPY public.users (id, email, password, created_at) FROM stdin;
1	asad@accelerateai.io	pbkdf2_sha256$390000$f2426a1afbc0438b13085924ae765445$aba32613153a82bd44fabf0b8e41562b55667f9343276a52d6b4799b4bda4952	2026-05-07 06:01:57.831407
\.


--
-- Name: aiid_jobs_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.aiid_jobs_id_seq', 1, false);


--
-- Name: articles_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.articles_id_seq', 1, false);


--
-- Name: controls_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.controls_id_seq', 1, false);


--
-- Name: extractions_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.extractions_id_seq', 1, false);


--
-- Name: feedback_samples_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.feedback_samples_id_seq', 1, false);


--
-- Name: jobs_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.jobs_id_seq', 3, true);


--
-- Name: prompt_versions_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.prompt_versions_id_seq', 1, false);


--
-- Name: risk_reviews_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.risk_reviews_id_seq', 1, false);


--
-- Name: risks_risk_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.risks_risk_id_seq', 1, false);


--
-- Name: tags_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.tags_id_seq', 1, false);


--
-- Name: users_id_seq; Type: SEQUENCE SET; Schema: public; Owner: postgres
--

SELECT pg_catalog.setval('public.users_id_seq', 1, true);


--
-- Name: aiid_jobs aiid_jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.aiid_jobs
    ADD CONSTRAINT aiid_jobs_pkey PRIMARY KEY (id);


--
-- Name: articles articles_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.articles
    ADD CONSTRAINT articles_pkey PRIMARY KEY (id);


--
-- Name: controls controls_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.controls
    ADD CONSTRAINT controls_pkey PRIMARY KEY (id);


--
-- Name: extraction_tags extraction_tags_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.extraction_tags
    ADD CONSTRAINT extraction_tags_pkey PRIMARY KEY (extraction_risk_id, tag_id);


--
-- Name: extractions extractions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.extractions
    ADD CONSTRAINT extractions_pkey PRIMARY KEY (id);


--
-- Name: feedback_samples feedback_samples_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.feedback_samples
    ADD CONSTRAINT feedback_samples_pkey PRIMARY KEY (id);


--
-- Name: jobs jobs_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.jobs
    ADD CONSTRAINT jobs_pkey PRIMARY KEY (id);


--
-- Name: prompt_versions prompt_versions_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.prompt_versions
    ADD CONSTRAINT prompt_versions_pkey PRIMARY KEY (id);


--
-- Name: risk_reviews risk_reviews_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.risk_reviews
    ADD CONSTRAINT risk_reviews_pkey PRIMARY KEY (id);


--
-- Name: risk_tags risk_tags_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.risk_tags
    ADD CONSTRAINT risk_tags_pkey PRIMARY KEY (risk_id, tag_id);


--
-- Name: risks risks_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.risks
    ADD CONSTRAINT risks_pkey PRIMARY KEY (risk_id);


--
-- Name: tags tags_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.tags
    ADD CONSTRAINT tags_pkey PRIMARY KEY (id);


--
-- Name: users users_pkey; Type: CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);


--
-- Name: ix_aiid_jobs_batch; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_aiid_jobs_batch ON public.aiid_jobs USING btree (batch);


--
-- Name: ix_aiid_jobs_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_aiid_jobs_id ON public.aiid_jobs USING btree (id);


--
-- Name: ix_aiid_jobs_kind; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_aiid_jobs_kind ON public.aiid_jobs USING btree (kind);


--
-- Name: ix_aiid_jobs_model_name; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_aiid_jobs_model_name ON public.aiid_jobs USING btree (model_name);


--
-- Name: ix_aiid_jobs_source; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_aiid_jobs_source ON public.aiid_jobs USING btree (source);


--
-- Name: ix_aiid_jobs_url; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_aiid_jobs_url ON public.aiid_jobs USING btree (url);


--
-- Name: ix_articles_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_articles_id ON public.articles USING btree (id);


--
-- Name: ix_articles_sha256; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_articles_sha256 ON public.articles USING btree (sha256);


--
-- Name: ix_articles_url; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_articles_url ON public.articles USING btree (url);


--
-- Name: ix_controls_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_controls_id ON public.controls USING btree (id);


--
-- Name: ix_extractions_article_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_extractions_article_id ON public.extractions USING btree (article_id);


--
-- Name: ix_extractions_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_extractions_id ON public.extractions USING btree (id);


--
-- Name: ix_extractions_risk_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_extractions_risk_id ON public.extractions USING btree (risk_id);


--
-- Name: ix_feedback_samples_correction_type; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_feedback_samples_correction_type ON public.feedback_samples USING btree (correction_type);


--
-- Name: ix_feedback_samples_created_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_feedback_samples_created_at ON public.feedback_samples USING btree (created_at);


--
-- Name: ix_feedback_samples_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_feedback_samples_id ON public.feedback_samples USING btree (id);


--
-- Name: ix_feedback_samples_llm_model_name; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_feedback_samples_llm_model_name ON public.feedback_samples USING btree (llm_model_name);


--
-- Name: ix_feedback_samples_quality_tier; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_feedback_samples_quality_tier ON public.feedback_samples USING btree (quality_tier);


--
-- Name: ix_feedback_samples_sample_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_feedback_samples_sample_status ON public.feedback_samples USING btree (sample_status);


--
-- Name: ix_feedback_samples_source_domain; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_feedback_samples_source_domain ON public.feedback_samples USING btree (source_domain);


--
-- Name: ix_feedback_samples_verdict; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_feedback_samples_verdict ON public.feedback_samples USING btree (verdict);


--
-- Name: ix_jobs_batch; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_jobs_batch ON public.jobs USING btree (batch);


--
-- Name: ix_jobs_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_jobs_id ON public.jobs USING btree (id);


--
-- Name: ix_jobs_kind; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_jobs_kind ON public.jobs USING btree (kind);


--
-- Name: ix_jobs_source; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_jobs_source ON public.jobs USING btree (source);


--
-- Name: ix_jobs_url; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_jobs_url ON public.jobs USING btree (url);


--
-- Name: ix_prompt_versions_created_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_prompt_versions_created_at ON public.prompt_versions USING btree (created_at);


--
-- Name: ix_prompt_versions_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_prompt_versions_id ON public.prompt_versions USING btree (id);


--
-- Name: ix_prompt_versions_is_active; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_prompt_versions_is_active ON public.prompt_versions USING btree (is_active);


--
-- Name: ix_prompt_versions_version_tag; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_prompt_versions_version_tag ON public.prompt_versions USING btree (version_tag);


--
-- Name: ix_risk_reviews_correction_type; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risk_reviews_correction_type ON public.risk_reviews USING btree (correction_type);


--
-- Name: ix_risk_reviews_created_at; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risk_reviews_created_at ON public.risk_reviews USING btree (created_at);


--
-- Name: ix_risk_reviews_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risk_reviews_id ON public.risk_reviews USING btree (id);


--
-- Name: ix_risk_reviews_model_name; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risk_reviews_model_name ON public.risk_reviews USING btree (model_name);


--
-- Name: ix_risk_reviews_risk_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risk_reviews_risk_id ON public.risk_reviews USING btree (risk_id);


--
-- Name: ix_risk_reviews_verdict; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risk_reviews_verdict ON public.risk_reviews USING btree (verdict);


--
-- Name: ix_risks_industry; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risks_industry ON public.risks USING btree (industry);


--
-- Name: ix_risks_model_name; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risks_model_name ON public.risks USING btree (model_name);


--
-- Name: ix_risks_primary_risk; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risks_primary_risk ON public.risks USING btree (primary_risk);


--
-- Name: ix_risks_review_status; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risks_review_status ON public.risks USING btree (review_status);


--
-- Name: ix_risks_risk_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risks_risk_id ON public.risks USING btree (risk_id);


--
-- Name: ix_risks_risk_title; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risks_risk_title ON public.risks USING btree (risk_title);


--
-- Name: ix_risks_risk_type_detected; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risks_risk_type_detected ON public.risks USING btree (risk_type_detected);


--
-- Name: ix_risks_sector; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_risks_sector ON public.risks USING btree (sector);


--
-- Name: ix_tags_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_tags_id ON public.tags USING btree (id);


--
-- Name: ix_tags_name; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_tags_name ON public.tags USING btree (name);


--
-- Name: ix_tags_namespace; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_tags_namespace ON public.tags USING btree (namespace);


--
-- Name: ix_users_email; Type: INDEX; Schema: public; Owner: postgres
--

CREATE UNIQUE INDEX ix_users_email ON public.users USING btree (email);


--
-- Name: ix_users_id; Type: INDEX; Schema: public; Owner: postgres
--

CREATE INDEX ix_users_id ON public.users USING btree (id);


--
-- Name: controls controls_extraction_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.controls
    ADD CONSTRAINT controls_extraction_id_fkey FOREIGN KEY (extraction_id) REFERENCES public.extractions(id);


--
-- Name: extraction_tags extraction_tags_extraction_risk_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.extraction_tags
    ADD CONSTRAINT extraction_tags_extraction_risk_id_fkey FOREIGN KEY (extraction_risk_id) REFERENCES public.extractions(id);


--
-- Name: extraction_tags extraction_tags_tag_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.extraction_tags
    ADD CONSTRAINT extraction_tags_tag_id_fkey FOREIGN KEY (tag_id) REFERENCES public.tags(id);


--
-- Name: extractions extractions_article_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.extractions
    ADD CONSTRAINT extractions_article_id_fkey FOREIGN KEY (article_id) REFERENCES public.articles(id);


--
-- Name: extractions extractions_risk_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.extractions
    ADD CONSTRAINT extractions_risk_id_fkey FOREIGN KEY (risk_id) REFERENCES public.risks(risk_id);


--
-- Name: risk_reviews risk_reviews_risk_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.risk_reviews
    ADD CONSTRAINT risk_reviews_risk_id_fkey FOREIGN KEY (risk_id) REFERENCES public.risks(risk_id) ON DELETE CASCADE;


--
-- Name: risk_tags risk_tags_risk_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.risk_tags
    ADD CONSTRAINT risk_tags_risk_id_fkey FOREIGN KEY (risk_id) REFERENCES public.risks(risk_id);


--
-- Name: risk_tags risk_tags_tag_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: postgres
--

ALTER TABLE ONLY public.risk_tags
    ADD CONSTRAINT risk_tags_tag_id_fkey FOREIGN KEY (tag_id) REFERENCES public.tags(id);


--
-- PostgreSQL database dump complete
--

\unrestrict gOPSeUetwUWQCCrWwDpnPa3mKvUprvs3Ofwt5u57B22XBnavlnzwjze5xdh5Yx5

