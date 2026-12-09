# 数据模型与证据链设计

> 目标：让“前沿议题”能够回溯到论文、原文片段、政策事件与人工编码，而不是只保存一个分数。

## 1. 研究项目与语料

### `research_projects`

- `id`
- `slug`
- `title_zh` / `title_en`
- `research_questions_json`
- `time_window_start` / `time_window_end`
- `status`: `draft | collecting | coding | reviewing | published`
- `created_by` / `created_at`

### `corpora`

- `id`
- `project_id`
- `layer`: `core_publishing | adjacent_theory_method | policy_industry`
- `source_layer`: `core_seed_journals | adjacent_filtered | external_manual`
- `name`
- `inclusion_criteria`
- `exclusion_criteria`
- `languages_json`
- `source_ids_json`

### `corpus_snapshots`

- `id`
- `corpus_id`
- `snapshot_at`
- `query_pack_version`
- `taxonomy_version`
- `record_count`
- `metadata_coverage_json`
- `raw_file_path`

## 2. 论文与来源

### `research_works`

- `id`
- `corpus_id`
- `openalex_id` UNIQUE
- `doi` UNIQUE
- `title`
- `title_zh`
- `abstract`
- `abstract_zh`
- `publication_year`
- `publication_date`
- `type`
- `source_layer`: `core_seed_journals | adjacent_filtered | external_manual`
- `type_gate_status`: `eligible | separate | excluded`
- `source_id`
- `journal_name`
- `publisher_name`
- `language`
- `is_oa`
- `oa_status`
- `oa_url`
- `apc_usd`
- `cited_by_count`
- `citation_snapshot_at`
- `raw_metadata_path`

### `work_locations`

- `id`
- `work_id`
- `landing_page_url`
- `pdf_url`
- `is_oa`
- `license`
- `version`

### `work_scope_classifications`

- `id`
- `work_id`
- `scope_class`: `core_publishing | adjacent_theory_method | policy_industry | exclude`
- `primary_object`: `journal | book | publisher | platform | workflow | author_editor_reviewer | reader_market | policy_system | other`
- `practice_problem`
- `stakeholders_json`
- `evaluation_target`: `journal | publisher | publishing_system | researcher | institution | discipline | country | none`
- `evaluation_use`: `journal_management | publishing_policy | collection_management | research_evaluation | metric_development | other`
- `practical_contribution`
- `boundary_evidence_quote`
- `boundary_confidence`
- `boundary_coder`
- `boundary_review_status`
- `boundary_rules_version`
- `rule_a_hits_json`
- `rule_b_hits_json`
- `rule_c_hits_json`
- `rule_suggested_scope`: `core_candidate | borderline | likely_excluded`
- `rule_version`
- `ai_suggested_scope`
- `ai_reason_zh`
- `ai_practice_tags_json`
- `ai_model`
- `ai_prompt_version`
- `ai_raw_output_path`
- `human_final_scope`
- `human_override_reason`
- `human_reviewed_by`
- `human_reviewed_at`

> 所有核心流动指标只使用 `human_final_scope = core_publishing` 的文献。规则和 AI 只提供候选，不直接决定最终入库。

### `prisma_flow_logs`

- `id`
- `project_id`
- `snapshot_id`
- `stage_order`
- `stage_name`
- `input_count`
- `excluded_count`
- `output_count`
- `exclusion_reasons_json`
- `created_at`

### `work_screening_events`

- `id`
- `work_id`
- `snapshot_id`
- `from_stage`
- `to_stage`
- `decision`
- `reason`
- `decider_type`: `rule | ai | human`
- `decider_id`
- `created_at`

## 3. 作者、机构与地理

### `author_profiles`

- `id`
- `openalex_author_id` UNIQUE
- `orcid` UNIQUE NULL
- `display_name`
- `display_name_zh`
- `works_count`
- `cited_by_count`
- `last_synced_at`

### `work_authorships`

- `id`
- `work_id`
- `author_profile_id`
- `raw_author_name`
- `author_position`
- `is_corresponding`
- `raw_affiliation`
- `institution_id`
- `institution_country_code`
- `match_confidence`
- `match_method`

### `institutions`

- `id`
- `openalex_institution_id` UNIQUE
- `ror_id`
- `display_name`
- `country_code`
- `type`

### `work_geography`

- `id`
- `work_id`
- `author_affiliation_countries_json`
- `study_object_countries_json`
- `journal_country`
- `publisher_country`
- `funding_countries_json`
- `un_m49_region`
- `world_bank_income_group`
- `analytical_group`: `china | global_south_excluding_china | global_north | other_or_unspecified`
- `coding_status`
- `confidence`
- `evidence_quote`
- `coded_by`
- `reviewed_by`

> 禁止用一个 `country` 字段替代上述所有地理含义。

## 4. 议题、方法与理论编码

### `taxonomy_versions`

- `id`
- `version`
- `released_at`
- `file_path`
- `notes`

### `work_codings`

- `id`
- `work_id`
- `taxonomy_version`
- `layer`: `issue | method | theory | object`
- `code`
- `label`
- `is_primary`
- `confidence`
- `evidence_quote`
- `evidence_location`: `abstract | fulltext | policy_document`
- `coder_type`: `rule | model | human`
- `coder_id`
- `coded_at`
- `review_status`: `pending | confirmed | rejected | needs_discussion`
- `reviewer_id`
- `reviewed_at`

### `work_research_orientations`

- `id`
- `work_id`
- `orientation`: `practice_workflow | policy_industry_governance | empirical_publishing_system | theory_critique`
- `is_primary`
- `confidence`
- `evidence_quote`
- `coder_id`
- `review_status`

> 研究取向与研究方法分开：取向描述论文服务出版实践的方式，方法描述分析技术。

### `coding_guidelines`

- `id`
- `taxonomy_version`
- `code`
- `definition`
- `include_when`
- `exclude_when`
- `positive_examples_json`
- `negative_examples_json`

## 5. 引文与理论流动

### `citation_edges`

- `id`
- `citing_work_id`
- `cited_work_id`
- `citation_snapshot_at`
- `raw_reference`

### `citation_contexts`

- `id`
- `citation_edge_id`
- `context_text`
- `context_page`
- `citation_function`: `supports | contrasts | method | background | theory | data`
- `theory_code`
- `confidence`
- `coder_id`

### `concept_mentions`

- `id`
- `work_id`
- `concept_original`
- `concept_normalized`
- `language`
- `theory_code`
- `evidence_quote`
- `is_translation`
- `translation_source`
- `translation_target`

### `theory_flow_edges`

- `id`
- `source_concept`
- `target_concept`
- `source_language`
- `target_language`
- `source_region`
- `target_region`
- `evidence_work_id`
- `evidence_context_id`
- `relation_type`: `cites | translates | extends | critiques | applies`
- `weight`
- `confidence`

## 6. 政策与产业事件

### `policy_events`

- `id`
- `country`
- `region`
- `event_date`
- `actor`
- `instrument_type`
- `topic_codes_json`
- `title`
- `summary`
- `source_url`
- `source_type`
- `evidence_quote`
- `verified_at`

### `publisher_profiles`

- `id`
- `name`
- `country`
- `ownership`
- `segments_json`
- `languages_json`
- `oa_model`
- `ai_policy_url`
- `annual_report_year`
- `notes`

## 7. 前沿评分与证据卡

### `frontier_scores`

- `id`
- `project_id`
- `topic_code`
- `snapshot_date`
- `citation_momentum`
- `publication_growth`
- `conceptual_novelty`
- `geographic_language_diversity`
- `citation_network_burst`
- `policy_industry_salience`
- `frontier_score`
- `data_confidence`
- `uncertainty`
- `score_explanation`

### `frontier_evidence_cards`

- `id`
- `frontier_score_id`
- `claim`
- `claim_type`: `growth | theory | policy | case | method`
- `supporting_work_ids_json`
- `supporting_policy_event_ids_json`
- `supporting_quote`
- `counter_evidence`
- `limitations`
- `review_status`
- `reviewer_id`

## 8. 最小审计要求

每次发布前沿榜必须同时导出：

1. 语料版本与时间窗；
2. 检索式版本；
3. 期刊/语言/国家覆盖；
4. 指标定义与权重；
5. 人工复核样本量与一致性；
6. 每个候选议题的证据卡；
7. 数据缺口与不确定性说明。
