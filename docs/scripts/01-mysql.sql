CREATE TABLE `ad_industry` (
  `id` int NOT NULL AUTO_INCREMENT,
  `code` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `name` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `sort` int NOT NULL,
  `enabled` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_ad_industry_code` (`code`),
  KEY `ix_ad_industry_enabled` (`enabled`),
  UNIQUE KEY `uk_ad_industry_code` (`code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `ad_project` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `mode` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `industry_id` int NULL,
  `template_id` int NULL,
  `dna_snapshot` json NULL,
  `source_text` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `script_json` json NULL,
  `storyboard_json` json NULL,
  `subtitle_json` json NULL,
  `audio_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `video_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `project_data` json NULL,
  `duration_seconds` int NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `error_message` varchar(2000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `cost` float NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_ad_project_status` (`status`),
  KEY `ix_ad_project_template_id` (`template_id`),
  KEY `ix_ad_project_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `ad_style_template` (
  `id` int NOT NULL AUTO_INCREMENT,
  `industry_id` int NULL,
  `style_name` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `style_dna` json NULL,
  `script_skeleton` json NULL,
  `transcript` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `preview_cover` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `demo_video_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `demo_project_id` int NULL,
  `demo_status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_title` varchar(512) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `hotspot_content_id` int NULL,
  `duration_seconds` int NULL,
  `prompt_version` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `error_message` varchar(2000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `sort` int NOT NULL,
  `created_by` int NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_ad_style_template_hotspot_content_id` (`hotspot_content_id`),
  KEY `ix_ad_style_template_industry_id` (`industry_id`),
  KEY `ix_ad_style_template_status` (`status`),
  UNIQUE KEY `uk_ad_tpl_hotspot_content` (`hotspot_content_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `apikey` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `user_id` int unsigned NOT NULL,
  `key` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `secret` varchar(128) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `name` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `enabled` tinyint(1) NOT NULL DEFAULT '1',
  `calls` int NOT NULL DEFAULT '0',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `last_used_at` datetime NULL,
  PRIMARY KEY (`id`),
  KEY `ix_apikey_user_id` (`user_id`),
  UNIQUE KEY `ux_apikey_key` (`key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `app_version` (
  `id` int NOT NULL AUTO_INCREMENT,
  `channel` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `platform` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `version` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `version_code` int NOT NULL,
  `file_name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `file_path` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `download_url` text COLLATE utf8mb4_0900_ai_ci NULL,
  `sha256` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `file_size` int NOT NULL,
  `release_notes` text COLLATE utf8mb4_0900_ai_ci NULL,
  `force_update` tinyint(1) NOT NULL,
  `is_active` tinyint(1) NOT NULL,
  `is_deleted` tinyint(1) NOT NULL,
  `gmt_create` datetime NOT NULL,
  `gmt_modified` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_app_version_channel` (`channel`),
  KEY `ix_app_version_is_active` (`is_active`),
  KEY `ix_app_version_is_deleted` (`is_deleted`),
  KEY `ix_app_version_platform` (`platform`),
  KEY `ix_app_version_version_code` (`version_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `appcontent` (
  `id` int NOT NULL AUTO_INCREMENT,
  `slug` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `title` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `content` text COLLATE utf8mb4_0900_ai_ci NULL,
  `updated_at` datetime NOT NULL,
  `title_en` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `content_en` text COLLATE utf8mb4_0900_ai_ci NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_appcontent_slug` (`slug`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `co_derivation` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `operation_key` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_project_id` int NOT NULL,
  `review_revision` int NOT NULL,
  `project_id` int NOT NULL,
  `evidence` json NOT NULL,
  `selected_sources` json NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_co_derivation_project_id` (`project_id`),
  KEY `ix_co_derivation_source_project_id` (`source_project_id`),
  KEY `ix_co_derivation_user_id` (`user_id`),
  UNIQUE KEY `uq_co_derivation_operation` (`user_id`, `operation_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `co_import_preview` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `file_fingerprint` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `rows` json NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_co_import_preview_project_id` (`project_id`),
  KEY `ix_co_import_preview_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `co_observation` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `snapshot_key` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `revision` int NOT NULL,
  `archived` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_co_observation_project_id` (`project_id`),
  KEY `ix_co_observation_user_id` (`user_id`),
  UNIQUE KEY `uq_co_snapshot` (`user_id`, `snapshot_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `co_observation_revision` (
  `id` int NOT NULL AUTO_INCREMENT,
  `observation_id` int NOT NULL,
  `revision` int NOT NULL,
  `snapshot` json NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_co_observation_revision_observation_id` (`observation_id`),
  UNIQUE KEY `uq_co_observation_revision` (`observation_id`, `revision`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `co_operation` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `operation_id` varchar(80) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `operation_key` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `payload_hash` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `kind` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `result` json NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_co_operation_project_id` (`project_id`),
  KEY `ix_co_operation_user_id` (`user_id`),
  UNIQUE KEY `uq_co_operation_owner_key` (`user_id`, `operation_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `co_review` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `revision` int NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_co_review_project_id` (`project_id`),
  KEY `ix_co_review_user_id` (`user_id`),
  UNIQUE KEY `uq_co_review_project` (`user_id`, `project_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `co_review_revision` (
  `id` int NOT NULL AUTO_INCREMENT,
  `review_id` int NOT NULL,
  `revision` int NOT NULL,
  `content` json NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_co_review_revision_review_id` (`review_id`),
  UNIQUE KEY `uq_co_review_revision` (`review_id`, `revision`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `collecttask` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `user_id` int unsigned NOT NULL,
  `tool` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `url` varchar(1024) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `status` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'pending',
  `title` varchar(512) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `nickname` varchar(128) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `size` bigint NOT NULL DEFAULT '0',
  `download` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `filename` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `archived` varchar(512) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `error` varchar(512) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `channel` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'web',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `finished_at` datetime NULL,
  PRIMARY KEY (`id`),
  KEY `ix_collecttask_status` (`status`),
  KEY `ix_collecttask_tool` (`tool`),
  KEY `ix_collecttask_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `comment_client_devices` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `device_id` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `public_key` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `name` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `platform` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `app_version` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `last_seen_at` datetime NULL,
  `revoked_at` datetime NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_comment_client_devices_created_at` (`created_at`),
  KEY `ix_comment_client_devices_status` (`status`),
  KEY `ix_comment_client_devices_user_id` (`user_id`),
  UNIQUE KEY `uk_comment_device_id` (`device_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `comment_interaction_batches` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `action` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `target_url` varchar(1024) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `target_summary` varchar(512) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `confirmed_by_user_id` int NULL,
  `confirmed_at` datetime NULL,
  `total_operations` int NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_comment_interaction_batches_created_at` (`created_at`),
  KEY `ix_comment_interaction_batches_platform` (`platform`),
  KEY `ix_comment_interaction_batches_status` (`status`),
  KEY `ix_comment_interaction_batches_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `comment_interaction_tasks` (
  `id` int NOT NULL AUTO_INCREMENT,
  `batch_id` int NOT NULL,
  `account_id` int NOT NULL,
  `comment_text` text COLLATE utf8mb4_0900_ai_ci NULL,
  `status` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `lease_token` varchar(64) COLLATE utf8mb4_0900_ai_ci NULL,
  `lease_device_id` varchar(64) COLLATE utf8mb4_0900_ai_ci NULL,
  `lease_expires_at` datetime NULL,
  `credential_version` int NOT NULL,
  `result_code` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `result_detail` text COLLATE utf8mb4_0900_ai_ci NULL,
  `started_at` datetime NULL,
  `finished_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_comment_interaction_tasks_account_id` (`account_id`),
  KEY `ix_comment_interaction_tasks_batch_id` (`batch_id`),
  KEY `ix_comment_interaction_tasks_lease_device_id` (`lease_device_id`),
  KEY `ix_comment_interaction_tasks_lease_expires_at` (`lease_expires_at`),
  KEY `ix_comment_interaction_tasks_status` (`status`),
  UNIQUE KEY `uk_comment_task_lease_token` (`lease_token`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `comment_login_invitations` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `device_id` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `secret_digest` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `login_session_id` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `material_version` int NOT NULL,
  `notice_version` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `completed_account_id` int NULL,
  `failure_reason` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `expires_at` datetime NULL,
  `completed_at` datetime NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_comment_login_invitations_created_at` (`created_at`),
  KEY `ix_comment_login_invitations_device_id` (`device_id`),
  KEY `ix_comment_login_invitations_expires_at` (`expires_at`),
  KEY `ix_comment_login_invitations_status` (`status`),
  KEY `ix_comment_login_invitations_user_id` (`user_id`),
  UNIQUE KEY `uk_comment_invitation_digest` (`secret_digest`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `comment_operation_audits` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `subject_type` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `subject_ref` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `event` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `result` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `device_id` varchar(64) COLLATE utf8mb4_0900_ai_ci NULL,
  `detail` text COLLATE utf8mb4_0900_ai_ci NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_comment_operation_audits_created_at` (`created_at`),
  KEY `ix_comment_operation_audits_event` (`event`),
  KEY `ix_comment_operation_audits_subject_type` (`subject_type`),
  KEY `ix_comment_operation_audits_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `comment_platform_accounts` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `platform_account_id` varchar(128) COLLATE utf8mb4_0900_ai_ci NULL,
  `display_name` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `avatar_url` varchar(1024) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `note` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `session_state` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `credential_version` int NOT NULL,
  `authorized_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_comment_platform_accounts_platform` (`platform`),
  KEY `ix_comment_platform_accounts_status` (`status`),
  KEY `ix_comment_platform_accounts_user_id` (`user_id`),
  UNIQUE KEY `uk_comment_account_owner_platform_id` (`user_id`, `platform`, `platform_account_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `comment_platform_credentials` (
  `id` int NOT NULL AUTO_INCREMENT,
  `account_id` int NOT NULL,
  `credential_type` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `version` int NOT NULL,
  `ciphertext` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `envelope_version` int NOT NULL,
  `key_version` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `health` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `is_current` tinyint(1) NOT NULL,
  `verified_at` datetime NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_comment_platform_credentials_account_id` (`account_id`),
  KEY `ix_comment_platform_credentials_created_at` (`created_at`),
  KEY `ix_comment_platform_credentials_health` (`health`),
  KEY `ix_comment_platform_credentials_is_current` (`is_current`),
  UNIQUE KEY `uk_comment_credential_account_type_version` (`account_id`, `credential_type`, `version`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `commissionrecord` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `user_id` int unsigned NOT NULL,
  `from_user_id` int unsigned NOT NULL,
  `from_username` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `recharge_amount` double NOT NULL DEFAULT '0',
  `amount` double NOT NULL DEFAULT '0',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `ix_commissionrecord_from_user_id` (`from_user_id`),
  KEY `ix_commissionrecord_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `content_variant` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `content_kind` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `draft_rev` int NOT NULL,
  `source` json NOT NULL,
  `baseline` json NOT NULL,
  `fields` json NOT NULL,
  `source_history` json NOT NULL,
  `validation` json NULL,
  `validation_history` json NOT NULL,
  `package_revision_id` int NULL,
  `archived_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_content_variant_project_id` (`project_id`),
  KEY `ix_content_variant_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `content_variant_operation` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `operation_key` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `payload_hash` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `snapshot` json NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_content_variant_operation_project_id` (`project_id`),
  KEY `ix_content_variant_operation_user_id` (`user_id`),
  UNIQUE KEY `uq_variant_operation_owner` (`user_id`, `operation_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `cookiehealthstatus` (
  `id` int NOT NULL AUTO_INCREMENT,
  `platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT 'yuanbao',
  `last_checked` datetime NULL,
  `last_status` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT 'unknown',
  `last_ok_at` datetime NULL,
  `consecutive_fail` int NOT NULL DEFAULT '0',
  `alerted` tinyint(1) NOT NULL DEFAULT '0',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_platform` (`platform`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `creation_analysis_candidate` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `correction_id` int NOT NULL,
  `goal` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `selected_ranges_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `selected_text` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `paragraphs_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `trust` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `operation_id` varbinary(512) NOT NULL,
  `payload_fingerprint` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_creation_analysis_candidate_correction_id` (`correction_id`),
  KEY `ix_creation_analysis_candidate_project_id` (`project_id`),
  KEY `ix_creation_analysis_candidate_user_id` (`user_id`),
  UNIQUE KEY `uq_analysis_candidate_op` (`user_id`, `operation_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `creation_analysis_correction` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `source_key` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `report_ref_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `source_fingerprint` varchar(80) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `asset_ref_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `original_text` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `original_times_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `body` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `times_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `correction_revision` int NOT NULL,
  `trust` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `operation_id` varbinary(512) NOT NULL,
  `payload_fingerprint` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_creation_analysis_correction_project_id` (`project_id`),
  KEY `ix_creation_analysis_correction_source_key` (`source_key`),
  KEY `ix_creation_analysis_correction_user_id` (`user_id`),
  UNIQUE KEY `uq_analysis_correction_op` (`user_id`, `operation_id`),
  UNIQUE KEY `uq_analysis_correction_revision` (`project_id`, `source_key`, `correction_revision`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `creation_asset` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `reference_key` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `reference` json NOT NULL,
  `name` varchar(200) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `kind` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `purpose` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `order` int NOT NULL,
  `fingerprint` varchar(160) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_author` varchar(200) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `usage_note` text COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `expires_at` datetime NULL,
  `rev` int NOT NULL,
  `archived_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_creation_asset_kind` (`kind`),
  KEY `ix_creation_asset_updated_at` (`updated_at`),
  KEY `ix_creation_asset_user_id` (`user_id`),
  UNIQUE KEY `uq_creation_asset_owner_reference` (`user_id`, `reference_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `creation_delivery_package` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `output_revision_id` int NOT NULL,
  `operation_key` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `payload_hash` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `snapshot` json NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_creation_delivery_package_output_revision_id` (`output_revision_id`),
  KEY `ix_creation_delivery_package_project_id` (`project_id`),
  KEY `ix_creation_delivery_package_user_id` (`user_id`),
  UNIQUE KEY `uq_creation_delivery_operation` (`user_id`, `operation_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `creation_generation_attempt` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `operation_key` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `payload_hash` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `snapshot` json NOT NULL,
  `state` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `rev` int NOT NULL,
  `task_ref` json NULL,
  `observations` json NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_creation_generation_attempt_project_id` (`project_id`),
  KEY `ix_creation_generation_attempt_user_id` (`user_id`),
  UNIQUE KEY `uq_creation_generation_operation` (`user_id`, `operation_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `creation_operation` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `operation_id` varchar(80) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `operation_key` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `payload_hash` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `project_id` int NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_creation_operation_project_id` (`project_id`),
  KEY `ix_creation_operation_user_id` (`user_id`),
  UNIQUE KEY `uq_creation_operation_owner_key` (`user_id`, `operation_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `creation_output_revision` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `operation_key` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `payload_hash` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `snapshot` json NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_creation_output_revision_project_id` (`project_id`),
  KEY `ix_creation_output_revision_user_id` (`user_id`),
  UNIQUE KEY `uq_creation_output_operation` (`user_id`, `operation_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `creation_project` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `title` varchar(200) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `goal` text COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `rev` int NOT NULL,
  `references` json NOT NULL,
  `selected_ref` json NULL,
  `archived_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_creation_project_updated_at` (`updated_at`),
  KEY `ix_creation_project_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `ct_asset` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `version` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `kind` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `role` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `name` varchar(200) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `stored_name` varchar(120) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `fingerprint` varchar(80) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `width` int NOT NULL,
  `height` int NOT NULL,
  `size` int NOT NULL,
  `usage_note` varchar(2000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_ct_asset_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `ct_layout` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `name` varchar(200) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `revision` int NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_ct_layout_project_id` (`project_id`),
  KEY `ix_ct_layout_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `ct_layout_revision` (
  `id` int NOT NULL AUTO_INCREMENT,
  `layout_id` int NOT NULL,
  `revision` int NOT NULL,
  `content` json NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_ct_layout_revision_layout_id` (`layout_id`),
  UNIQUE KEY `uq_ct_layout_revision` (`layout_id`, `revision`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `ct_operation` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `operation_key` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `payload_hash` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `kind` varchar(40) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `result` json NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_ct_operation_user_id` (`user_id`),
  UNIQUE KEY `uq_ct_operation` (`user_id`, `operation_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `ct_private_record` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `kind` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `name` varchar(200) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `revision` int NOT NULL,
  `archived` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_ct_private_record_kind` (`kind`),
  KEY `ix_ct_private_record_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `ct_private_revision` (
  `id` int NOT NULL AUTO_INCREMENT,
  `record_id` int NOT NULL,
  `revision` int NOT NULL,
  `content` json NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_ct_private_revision_record_id` (`record_id`),
  UNIQUE KEY `uq_ct_private_revision` (`record_id`, `revision`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `ct_render_snapshot` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `layout_id` int NOT NULL,
  `layout_revision` int NOT NULL,
  `fingerprint` varchar(80) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `content` json NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_ct_render_snapshot_layout_id` (`layout_id`),
  KEY `ix_ct_render_snapshot_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `desktop_comment_binding` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `platform` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `binding_key` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_desktop_comment_binding_platform` (`platform`),
  KEY `ix_desktop_comment_binding_user_id` (`user_id`),
  UNIQUE KEY `uq_dc_binding_owner_platform_key` (`user_id`, `platform`, `binding_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `desktop_comment_expansion` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `request_id` varchar(36) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `amount` float NOT NULL,
  `wallet_transaction_id` int NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_desktop_comment_expansion_user_id` (`user_id`),
  KEY `ix_desktop_comment_expansion_wallet_transaction_id` (`wallet_transaction_id`),
  UNIQUE KEY `uq_dc_expansion_user_request` (`user_id`, `request_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `dhasset` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `kind` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'portrait',
  `name` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `oss_path` varchar(512) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `url` text COLLATE utf8mb4_unicode_ci NULL,
  `mime` varchar(128) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `size` int NOT NULL DEFAULT '0',
  `meta_json` text COLLATE utf8mb4_unicode_ci NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `ix_dhasset_kind` (`kind`),
  KEY `ix_dhasset_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `edit_project` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `title` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `edl` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `rev` int NOT NULL,
  `script_id` int NULL,
  `source` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `cover_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `duration` float NOT NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `deleted_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_edit_project_script_id` (`script_id`),
  KEY `ix_edit_project_status` (`status`),
  KEY `ix_edit_project_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `edit_render_job` (
  `id` int NOT NULL AUTO_INCREMENT,
  `project_id` int NOT NULL,
  `user_id` int NOT NULL,
  `edl_snapshot` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `target` json NULL,
  `where` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `progress` float NOT NULL,
  `stage` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `output_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `cover_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `output_size` int NOT NULL,
  `duration` float NOT NULL,
  `cost` float NOT NULL,
  `billed` tinyint(1) NOT NULL,
  `txn_id` int NULL,
  `error` varchar(2000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `started_at` datetime NULL,
  `finished_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_edit_render_job_project_id` (`project_id`),
  KEY `ix_edit_render_job_status` (`status`),
  KEY `ix_edit_render_job_txn_id` (`txn_id`),
  KEY `ix_edit_render_job_user_id` (`user_id`),
  KEY `ix_edit_render_job_where` (`where`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `entitlement` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `user_id` int unsigned NOT NULL,
  `tool` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `plan_code` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'free',
  `period` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'monthly',
  `cycle_start` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `used` int NOT NULL DEFAULT '0',
  `expire_at` datetime NULL,
  `status` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'active',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `ix_entitlement_tool` (`tool`),
  KEY `ix_entitlement_user_id` (`user_id`),
  UNIQUE KEY `uk_entitlement_user_tool` (`user_id`, `tool`),
  UNIQUE KEY `ux_entitlement_user_tool` (`user_id`, `tool`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `feedback` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NULL,
  `username` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `content` text COLLATE utf8mb4_0900_ai_ci NULL,
  `contact` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `app_version` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `platform` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `admin_note` text COLLATE utf8mb4_0900_ai_ci NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_feedback_source` (`source`),
  KEY `ix_feedback_status` (`status`),
  KEY `ix_feedback_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `genhistory` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `kind` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `mode` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `title` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `task_ref` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `inputs_json` text COLLATE utf8mb4_0900_ai_ci NULL,
  `outputs_json` text COLLATE utf8mb4_0900_ai_ci NULL,
  `cost` float NOT NULL,
  `error` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_genhistory_created_at` (`created_at`),
  KEY `ix_genhistory_kind` (`kind`),
  KEY `ix_genhistory_status` (`status`),
  KEY `ix_genhistory_task_ref` (`task_ref`),
  KEY `ix_genhistory_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `guestdevice` (
  `id` int NOT NULL AUTO_INCREMENT,
  `openid` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `unionid` varchar(255) COLLATE utf8mb4_0900_ai_ci NULL,
  `token` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `client` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `quota_day` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `quota_used` int NOT NULL,
  `total_downloads` int NOT NULL,
  `user_id` int NULL,
  `created_at` datetime NOT NULL,
  `last_seen_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_guestdevice_openid` (`openid`),
  UNIQUE KEY `ix_guestdevice_token` (`token`),
  KEY `ix_guestdevice_unionid` (`unionid`),
  KEY `ix_guestdevice_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `guestusage` (
  `id` int NOT NULL AUTO_INCREMENT,
  `guest_id` int NOT NULL,
  `tool` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `link` varchar(1024) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `title` varchar(512) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `size` int NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `detail` varchar(512) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `client` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_guestusage_guest_id` (`guest_id`),
  KEY `ix_guestusage_tool` (`tool`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_anchor` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `name` varchar(80) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `video_oss_path` varchar(512) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `video_url` text COLLATE utf8mb4_0900_ai_ci NULL,
  `duration_seconds` float NOT NULL,
  `size` int NOT NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_anchor_status` (`status`),
  KEY `ix_hs_anchor_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_broadcast` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `source_type` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_id` int NULL,
  `source_title` varchar(512) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `script` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `voice_ref` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `voice_name` varchar(80) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `anchor_id` int NULL,
  `anchor_name` varchar(80) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `anchor_video_url` text COLLATE utf8mb4_0900_ai_ci NULL,
  `audio_url` text COLLATE utf8mb4_0900_ai_ci NULL,
  `video_url` text COLLATE utf8mb4_0900_ai_ci NULL,
  `task_ref` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `stage` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `cost` float NOT NULL,
  `error_message` varchar(2000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_broadcast_created_at` (`created_at`),
  KEY `ix_hs_broadcast_status` (`status`),
  KEY `ix_hs_broadcast_task_ref` (`task_ref`),
  KEY `ix_hs_broadcast_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_content` (
  `id` int NOT NULL AUTO_INCREMENT,
  `platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `platform_content_id` varchar(128) COLLATE utf8mb4_0900_ai_ci NULL,
  `content_type` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `canonical_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `canonical_url_hash` varchar(64) COLLATE utf8mb4_0900_ai_ci NULL,
  `title` varchar(1000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `description` text COLLATE utf8mb4_0900_ai_ci NULL,
  `author_id` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `author_name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `author_homepage_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `author_follower_count` int NULL,
  `cover_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `media_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `duration_seconds` int NULL,
  `published_at` datetime NULL,
  `discovered_at` datetime NOT NULL,
  `last_collected_at` datetime NOT NULL,
  `source_type` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_id` int NULL,
  `category_code` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `hashtags` json NULL,
  `raw_payload` json NULL,
  `view_count` int NULL,
  `like_count` int NULL,
  `comment_count` int NULL,
  `collect_count` int NULL,
  `share_count` int NULL,
  `platform_rank` int NULL,
  `growth_1h` decimal(18,4) NULL,
  `growth_6h` decimal(18,4) NULL,
  `growth_24h` decimal(18,4) NULL,
  `hot_score` decimal(8,4) NOT NULL DEFAULT '0.0000',
  `trend_stage` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `active_status` tinyint(1) NOT NULL,
  `extraction_status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `analysis_status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `text_fingerprint` varchar(64) COLLATE utf8mb4_0900_ai_ci NULL,
  `score_calculated_at` datetime NULL,
  `deleted_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_content_active_status` (`active_status`),
  KEY `ix_hs_content_analysis_status` (`analysis_status`),
  KEY `ix_hs_content_category_code` (`category_code`),
  KEY `ix_hs_content_discovered_at` (`discovered_at`),
  KEY `ix_hs_content_extraction_status` (`extraction_status`),
  KEY `ix_hs_content_hot_score` (`hot_score`),
  KEY `ix_hs_content_platform` (`platform`),
  KEY `ix_hs_content_published_at` (`published_at`),
  KEY `ix_hs_content_text_fingerprint` (`text_fingerprint`),
  KEY `ix_hs_content_trend_stage` (`trend_stage`),
  UNIQUE KEY `uk_platform_content` (`platform`, `platform_content_id`),
  UNIQUE KEY `uk_platform_url_hash` (`platform`, `canonical_url_hash`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_content_ai_analysis` (
  `id` int NOT NULL AUTO_INCREMENT,
  `content_id` int NOT NULL,
  `model_provider` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `model_name` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `prompt_version` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `summary` text COLLATE utf8mb4_0900_ai_ci NULL,
  `core_points` json NULL,
  `hook_text` text COLLATE utf8mb4_0900_ai_ci NULL,
  `structure_data` json NULL,
  `target_audience` json NULL,
  `emotion_tags` json NULL,
  `content_tags` json NULL,
  `rewrite_angles` json NULL,
  `risk_flags` json NULL,
  `embedding_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `text_fingerprint` varchar(64) COLLATE utf8mb4_0900_ai_ci NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `token_usage` int NOT NULL,
  `error_message` varchar(2000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `analyzed_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_content_ai_analysis_content_id` (`content_id`),
  KEY `ix_hs_content_ai_analysis_status` (`status`),
  KEY `ix_hs_content_ai_analysis_text_fingerprint` (`text_fingerprint`),
  UNIQUE KEY `uk_content_prompt` (`content_id`, `prompt_version`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_content_metric_snapshot` (
  `id` int NOT NULL AUTO_INCREMENT,
  `content_id` int NOT NULL,
  `snapshot_bucket` datetime NOT NULL,
  `collected_at` datetime NOT NULL,
  `view_count` int NULL,
  `like_count` int NULL,
  `comment_count` int NULL,
  `collect_count` int NULL,
  `share_count` int NULL,
  `author_follower_count` int NULL,
  `platform_rank` int NULL,
  `metric_available` json NULL,
  `collect_status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `error_code` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_content_metric_snapshot_content_id` (`content_id`),
  KEY `ix_hs_content_metric_snapshot_snapshot_bucket` (`snapshot_bucket`),
  UNIQUE KEY `uk_content_bucket` (`content_id`, `snapshot_bucket`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_content_score_snapshot` (
  `id` int NOT NULL AUTO_INCREMENT,
  `content_id` int NOT NULL,
  `snapshot_bucket` datetime NOT NULL,
  `growth_velocity_score` decimal(8,4) NULL,
  `engagement_score` decimal(8,4) NULL,
  `acceleration_score` decimal(8,4) NULL,
  `freshness_score` decimal(8,4) NULL,
  `cross_platform_score` decimal(8,4) NULL,
  `hot_score` decimal(8,4) NOT NULL DEFAULT '0.0000',
  `trend_stage` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `feature_data` json NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_content_score_snapshot_content_id` (`content_id`),
  KEY `ix_hs_content_score_snapshot_snapshot_bucket` (`snapshot_bucket`),
  UNIQUE KEY `uk_content_score_bucket` (`content_id`, `snapshot_bucket`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_content_text` (
  `id` int NOT NULL AUTO_INCREMENT,
  `content_id` int NOT NULL,
  `text_type` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `language_code` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `raw_text` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `clean_text` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `oss_file_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `provider` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `provider_task_id` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `confidence` decimal(8,4) NULL,
  `error_message` varchar(2000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_content_text_content_id` (`content_id`),
  KEY `ix_hs_content_text_status` (`status`),
  UNIQUE KEY `uk_content_text_type` (`content_id`, `text_type`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_job_item` (
  `id` int NOT NULL AUTO_INCREMENT,
  `job_run_id` int NOT NULL,
  `item_type` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `item_key` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `retry_count` int NOT NULL,
  `started_at` datetime NULL,
  `finished_at` datetime NULL,
  `request_data` json NULL,
  `result_data` json NULL,
  `error_code` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `error_message` varchar(4000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_job_item_job_run_id` (`job_run_id`),
  KEY `ix_hs_job_item_platform` (`platform`),
  KEY `ix_hs_job_item_status` (`status`),
  UNIQUE KEY `uk_job_item` (`job_run_id`, `item_type`, `item_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_job_run` (
  `id` int NOT NULL AUTO_INCREMENT,
  `job_type` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `schedule_bucket` datetime NOT NULL,
  `trigger_type` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `started_at` datetime NULL,
  `finished_at` datetime NULL,
  `total_count` int NOT NULL,
  `success_count` int NOT NULL,
  `failure_count` int NOT NULL,
  `skipped_count` int NOT NULL,
  `retry_count` int NOT NULL,
  `request_data` json NULL,
  `result_data` json NULL,
  `error_code` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `error_message` varchar(4000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `worker_instance` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `operator` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_job_run_created_at` (`created_at`),
  KEY `ix_hs_job_run_job_type` (`job_type`),
  KEY `ix_hs_job_run_schedule_bucket` (`schedule_bucket`),
  KEY `ix_hs_job_run_status` (`status`),
  UNIQUE KEY `uk_job_schedule_platform` (`job_type`, `schedule_bucket`, `platform`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_keyword` (
  `id` int NOT NULL AUTO_INCREMENT,
  `keyword` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `category_code` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `platform_scope` json NULL,
  `enabled` tinyint(1) NOT NULL,
  `priority` int NOT NULL,
  `last_collected_at` datetime NULL,
  `created_by` int NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_keyword_enabled` (`enabled`),
  UNIQUE KEY `uk_keyword_category` (`keyword`, `category_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_platform_source` (
  `id` int NOT NULL AUTO_INCREMENT,
  `platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_type` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_name` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_config` json NULL,
  `secret_ref` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `enabled` tinyint(1) NOT NULL,
  `priority` int NOT NULL,
  `request_interval_ms` int NOT NULL,
  `max_requests_per_hour` int NULL,
  `collect_interval_minutes` int NOT NULL,
  `last_success_at` datetime NULL,
  `last_failure_at` datetime NULL,
  `consecutive_failures` int NOT NULL,
  `paused_until` datetime NULL,
  `last_error` varchar(1000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_platform_source_enabled` (`enabled`),
  KEY `ix_hs_platform_source_platform` (`platform`),
  KEY `ix_hs_platform_source_source_type` (`source_type`),
  UNIQUE KEY `uk_platform_source_name` (`platform`, `source_type`, `source_name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_rewrite_result` (
  `id` int NOT NULL AUTO_INCREMENT,
  `rewrite_task_id` int NOT NULL,
  `version_no` int NOT NULL,
  `title` varchar(1000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `content` longtext COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `structured_content` json NULL,
  `model_provider` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `model_name` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `token_usage` int NOT NULL,
  `cost` float NOT NULL,
  `user_edited_content` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `selected_status` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_rewrite_result_rewrite_task_id` (`rewrite_task_id`),
  UNIQUE KEY `uk_task_version` (`rewrite_task_id`, `version_no`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_rewrite_task` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `source_type` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_id` int NOT NULL,
  `source_title` varchar(512) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `rewrite_mode` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `target_platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `target_format` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `tone` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `target_audience` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `account_profile` varchar(500) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `forbidden_words` varchar(500) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `custom_requirement` text COLLATE utf8mb4_0900_ai_ci NULL,
  `prompt_version` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `error_message` varchar(2000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_rewrite_task_created_at` (`created_at`),
  KEY `ix_hs_rewrite_task_source_id` (`source_id`),
  KEY `ix_hs_rewrite_task_source_type` (`source_type`),
  KEY `ix_hs_rewrite_task_status` (`status`),
  KEY `ix_hs_rewrite_task_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_seed_author` (
  `id` int NOT NULL AUTO_INCREMENT,
  `platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `platform_author_id` varchar(128) COLLATE utf8mb4_0900_ai_ci NULL,
  `author_name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `homepage_url` varchar(1024) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `category_code` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `enabled` tinyint(1) NOT NULL,
  `last_collected_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_seed_author_enabled` (`enabled`),
  KEY `ix_hs_seed_author_platform` (`platform`),
  UNIQUE KEY `uk_platform_author` (`platform`, `platform_author_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_topic` (
  `id` int NOT NULL AUTO_INCREMENT,
  `topic_code` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `topic_name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `topic_summary` text COLLATE utf8mb4_0900_ai_ci NULL,
  `category_code` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `keywords` json NULL,
  `platform_count` int NOT NULL,
  `content_count` int NOT NULL,
  `hot_score` decimal(8,4) NOT NULL DEFAULT '0.0000',
  `trend_stage` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `top_content_id` int NULL,
  `first_discovered_at` datetime NOT NULL,
  `last_active_at` datetime NOT NULL,
  `centroid_embedding_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `ai_summary_version` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `ai_summary_updated_at` datetime NULL,
  `manual_status` tinyint(1) NOT NULL,
  `active_status` tinyint(1) NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_topic_active_status` (`active_status`),
  KEY `ix_hs_topic_category_code` (`category_code`),
  KEY `ix_hs_topic_hot_score` (`hot_score`),
  KEY `ix_hs_topic_last_active_at` (`last_active_at`),
  UNIQUE KEY `ix_hs_topic_topic_code` (`topic_code`),
  KEY `ix_hs_topic_trend_stage` (`trend_stage`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_topic_ai_analysis` (
  `id` int NOT NULL AUTO_INCREMENT,
  `topic_id` int NOT NULL,
  `analysis_version` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `model_provider` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `model_name` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `topic_name_suggestion` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `summary` text COLLATE utf8mb4_0900_ai_ci NULL,
  `background` text COLLATE utf8mb4_0900_ai_ci NULL,
  `rising_reason` text COLLATE utf8mb4_0900_ai_ci NULL,
  `target_audience` json NULL,
  `emotion_tags` json NULL,
  `high_frequency_keywords` json NULL,
  `title_patterns` json NULL,
  `hook_patterns` json NULL,
  `content_structures` json NULL,
  `rewrite_angles` json NULL,
  `risk_flags` json NULL,
  `recommended_formats` json NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_content_ids` json NULL,
  `token_usage` int NOT NULL,
  `error_message` varchar(2000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `analyzed_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_topic_ai_analysis_status` (`status`),
  KEY `ix_hs_topic_ai_analysis_topic_id` (`topic_id`),
  UNIQUE KEY `uk_topic_analysis_version` (`topic_id`, `analysis_version`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_topic_content` (
  `id` int NOT NULL AUTO_INCREMENT,
  `topic_id` int NOT NULL,
  `content_id` int NOT NULL,
  `similarity_score` decimal(8,6) NULL,
  `relation_type` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `content_rank` int NULL,
  `is_representative` tinyint(1) NOT NULL,
  `joined_at` datetime NOT NULL,
  `removed_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_topic_content_content_id` (`content_id`),
  KEY `ix_hs_topic_content_topic_id` (`topic_id`),
  UNIQUE KEY `uk_topic_content` (`topic_id`, `content_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hs_topic_metric_snapshot` (
  `id` int NOT NULL AUTO_INCREMENT,
  `topic_id` int NOT NULL,
  `snapshot_bucket` datetime NOT NULL,
  `hot_score` decimal(8,4) NOT NULL DEFAULT '0.0000',
  `trend_stage` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `platform_count` int NOT NULL,
  `content_count` int NOT NULL,
  `new_content_count` int NOT NULL,
  `top_content_score` decimal(8,4) NULL,
  `avg_top5_score` decimal(8,4) NULL,
  `metric_data` json NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_hs_topic_metric_snapshot_snapshot_bucket` (`snapshot_bucket`),
  KEY `ix_hs_topic_metric_snapshot_topic_id` (`topic_id`),
  UNIQUE KEY `uk_topic_bucket` (`topic_id`, `snapshot_bucket`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `mediaasset` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `source` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `origin_task_id` int NULL,
  `filename` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `stored_name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `size` int NOT NULL,
  `duration` float NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `tags` json NULL,
  `category` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `kind` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT 'video',
  `source_platform` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `origin_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `license` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT 'user',
  `oss_key` varchar(1024) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `version` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  PRIMARY KEY (`id`),
  KEY `ix_mediaasset_origin_task_id` (`origin_task_id`),
  KEY `ix_mediaasset_source` (`source`),
  KEY `ix_mediaasset_status` (`status`),
  KEY `ix_mediaasset_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `membershiprecord` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `user_id` int unsigned NOT NULL,
  `username` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `tool` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `plan_code` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `plan_name` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `period` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'monthly',
  `action` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'open',
  `source` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'paid',
  `amount` double NOT NULL DEFAULT '0',
  `order_no` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `start_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `expire_at` datetime NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `ix_membershiprecord_source` (`source`),
  KEY `ix_membershiprecord_tool` (`tool`),
  KEY `ix_membershiprecord_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `opstask` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `action` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `status` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'success',
  `trigger` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'manual',
  `operator` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `result` text COLLATE utf8mb4_unicode_ci NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `finished_at` datetime NULL,
  PRIMARY KEY (`id`),
  KEY `ix_opstask_action` (`action`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `ossusage` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `username` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `kind` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `title` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `billed` tinyint(1) NOT NULL,
  `amount` float NOT NULL,
  `txn_id` int NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `channel` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_ossusage_created_at` (`created_at`),
  KEY `ix_ossusage_kind` (`kind`),
  KEY `ix_ossusage_txn_id` (`txn_id`),
  KEY `ix_ossusage_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `payorder` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `order_no` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `user_id` int unsigned NOT NULL,
  `amount` double NOT NULL DEFAULT '0',
  `method` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'wechat',
  `status` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'pending',
  `provider_id` varchar(128) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `kind` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'recharge',
  `tool` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `plan_code` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `period` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'monthly',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `paid_at` datetime NULL,
  `product_id` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `xpay_env` int NULL,
  `delivered_at` datetime NULL,
  `refunded_at` datetime NULL,
  `entitlement_start_at` datetime NULL,
  `entitlement_expire_at` datetime NULL,
  `xpay_transaction_id` varchar(128) COLLATE utf8mb4_unicode_ci NULL,
  PRIMARY KEY (`id`),
  KEY `ix_payorder_kind` (`kind`),
  KEY `ix_payorder_user_id` (`user_id`),
  UNIQUE KEY `uk_payorder_xpay_transaction` (`xpay_transaction_id`),
  UNIQUE KEY `ux_payorder_order_no` (`order_no`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `plan` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `code` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `name` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `monthly_price` double NOT NULL DEFAULT '0',
  `monthly_quota` int NOT NULL DEFAULT '0',
  `is_unlimited` tinyint(1) NOT NULL DEFAULT '0',
  `annual_discount` double NOT NULL,
  `sort` int NOT NULL DEFAULT '0',
  `enabled` tinyint(1) NOT NULL DEFAULT '1',
  `name_en` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  PRIMARY KEY (`id`),
  UNIQUE KEY `ux_plan_code` (`code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `platformcookie` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `platform` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL,
  `name` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `cookie` text COLLATE utf8mb4_unicode_ci NULL,
  `storage_state` longtext COLLATE utf8mb4_unicode_ci NULL,
  `enabled` tinyint(1) NOT NULL DEFAULT '1',
  `note` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ux_platformcookie_platform` (`platform`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `rechargerecord` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `user_id` int unsigned NOT NULL,
  `amount` double NOT NULL DEFAULT '0',
  `method` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'manual',
  `note` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `ix_rechargerecord_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `redemptionbatch` (
  `id` int NOT NULL AUTO_INCREMENT,
  `plan_code` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `tool` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `period` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `count` int NOT NULL,
  `redeem_deadline` datetime NULL,
  `note` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_by` int NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `redemptioncode` (
  `id` int NOT NULL AUTO_INCREMENT,
  `code` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `plan_code` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `tool` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `period` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `used_by` int NULL,
  `used_at` datetime NULL,
  `redeem_deadline` datetime NULL,
  `batch_id` int NULL,
  `note` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_redemptioncode_batch_id` (`batch_id`),
  UNIQUE KEY `ix_redemptioncode_code` (`code`),
  KEY `ix_redemptioncode_status` (`status`),
  KEY `ix_redemptioncode_used_by` (`used_by`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `rewritejob` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `asset_id` int NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `transcript` text COLLATE utf8mb4_0900_ai_ci NULL,
  `rewritten` text COLLATE utf8mb4_0900_ai_ci NULL,
  `synth_status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `error` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  `source_url` varchar(1024) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  PRIMARY KEY (`id`),
  KEY `ix_rewritejob_asset_id` (`asset_id`),
  KEY `ix_rewritejob_status` (`status`),
  KEY `ix_rewritejob_synth_status` (`synth_status`),
  KEY `ix_rewritejob_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `sc_item` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `render_job_id` int NOT NULL,
  `project_id` int NULL,
  `template_id` int NULL,
  `industry_id` int NULL,
  `title` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `description` varchar(1000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `video_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `cover_url` varchar(2048) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `duration` float NOT NULL,
  `consented` tinyint(1) NOT NULL,
  `consented_at` datetime NULL,
  `author_alias` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `reject_reason` varchar(500) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `reviewed_by` int NULL,
  `reviewed_at` datetime NULL,
  `views` int NOT NULL,
  `likes` int NOT NULL,
  `featured` tinyint(1) NOT NULL,
  `sort` int NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_sc_item_created_at` (`created_at`),
  KEY `ix_sc_item_featured` (`featured`),
  KEY `ix_sc_item_industry_id` (`industry_id`),
  KEY `ix_sc_item_project_id` (`project_id`),
  KEY `ix_sc_item_render_job_id` (`render_job_id`),
  KEY `ix_sc_item_status` (`status`),
  KEY `ix_sc_item_template_id` (`template_id`),
  KEY `ix_sc_item_user_id` (`user_id`),
  UNIQUE KEY `uk_sc_render_job` (`render_job_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `sc_like` (
  `id` int NOT NULL AUTO_INCREMENT,
  `item_id` int NOT NULL,
  `user_id` int NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_sc_like_item_id` (`item_id`),
  KEY `ix_sc_like_user_id` (`user_id`),
  UNIQUE KEY `uk_sc_like` (`item_id`, `user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `script_doc` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `project_id` int NOT NULL,
  `title` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `rev` int NOT NULL,
  `current_version_id` int NULL,
  `archived_at` datetime NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_script_doc_current_version_id` (`current_version_id`),
  KEY `ix_script_doc_project_id` (`project_id`),
  KEY `ix_script_doc_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `script_operation` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `operation_id` varbinary(512) NOT NULL,
  `action` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `fingerprint` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `result_json` text COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_script_operation_user_id` (`user_id`),
  UNIQUE KEY `uk_script_operation_owner_id` (`user_id`, `operation_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `script_version` (
  `id` int NOT NULL AUTO_INCREMENT,
  `doc_id` int NOT NULL,
  `user_id` int NOT NULL,
  `body` longtext COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `parent_version_id` int NULL,
  `source_refs_json` text COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `operation` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_by` int NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_script_version_doc_id` (`doc_id`),
  KEY `ix_script_version_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `setting` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `key` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `value` text COLLATE utf8mb4_unicode_ci NULL,
  `group` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'general',
  `is_secret` tinyint(1) NOT NULL DEFAULT '0',
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ux_setting_key` (`key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `shedlock` (
  `name` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `lock_until` datetime NOT NULL,
  `locked_at` datetime NOT NULL,
  `locked_by` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  PRIMARY KEY (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `skban` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `reason` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_by` int NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_skban_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `skusage` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `username` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `feature` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `model` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `units` float NOT NULL,
  `unit_type` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `est_cost` float NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `note` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `channel` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_skusage_created_at` (`created_at`),
  KEY `ix_skusage_feature` (`feature`),
  KEY `ix_skusage_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `synthtask` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `job_id` int NOT NULL,
  `asset_id` int NOT NULL,
  `provider` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `task_ref` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `video_url` text COLLATE utf8mb4_0900_ai_ci NULL,
  `error` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_synthtask_asset_id` (`asset_id`),
  KEY `ix_synthtask_job_id` (`job_id`),
  KEY `ix_synthtask_provider` (`provider`),
  KEY `ix_synthtask_status` (`status`),
  KEY `ix_synthtask_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `upscalejob` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `filename` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `stored_name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `size` int NOT NULL,
  `duration` float NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `stage` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_key` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `job_ref` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `video_url` text COLLATE utf8mb4_0900_ai_ci NULL,
  `billing` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `cost` float NOT NULL,
  `error` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_upscalejob_billing` (`billing`),
  KEY `ix_upscalejob_status` (`status`),
  KEY `ix_upscalejob_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `usagerecord` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `user_id` int unsigned NOT NULL,
  `tool` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'video-download',
  `link` varchar(1024) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `title` varchar(512) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `size` bigint NOT NULL DEFAULT '0',
  `cost` double NOT NULL DEFAULT '0',
  `status` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'success',
  `detail` varchar(512) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `billing` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'per_use',
  `channel` varchar(16) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'web',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `ix_usagerecord_billing` (`billing`),
  KEY `ix_usagerecord_tool` (`tool`),
  KEY `ix_usagerecord_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `user` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `username` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `password_hash` varchar(128) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `salt` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `balance` double NOT NULL DEFAULT '0',
  `commission_balance` double NOT NULL DEFAULT '0',
  `is_admin` tinyint(1) NOT NULL DEFAULT '0',
  `token` varchar(128) COLLATE utf8mb4_unicode_ci NULL,
  `referrer_id` int unsigned NULL,
  `referral_code` varchar(32) COLLATE utf8mb4_unicode_ci NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `allow_transcribe` tinyint(1) NOT NULL DEFAULT '0',
  `is_svip` tinyint(1) NOT NULL DEFAULT '0',
  PRIMARY KEY (`id`),
  KEY `ix_user_referrer_id` (`referrer_id`),
  KEY `ix_user_token` (`token`),
  UNIQUE KEY `ux_user_referral_code` (`referral_code`),
  UNIQUE KEY `ux_user_username` (`username`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `userlock` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `reason` varchar(500) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `balance_cleared` double NOT NULL DEFAULT '0',
  `commission_cleared` double NOT NULL DEFAULT '0',
  `created_by` int NOT NULL DEFAULT '0',
  `created_by_name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_userlock_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `userlocklog` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `username` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `action` varchar(20) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `reason` varchar(500) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `balance_before` double NOT NULL DEFAULT '0',
  `commission_before` double NOT NULL DEFAULT '0',
  `balance_after` double NOT NULL DEFAULT '0',
  `commission_after` double NOT NULL DEFAULT '0',
  `restored` tinyint(1) NOT NULL DEFAULT '0',
  `operator_id` int NOT NULL DEFAULT '0',
  `operator_name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_userlocklog_action` (`action`),
  KEY `ix_userlocklog_created` (`created_at`),
  KEY `ix_userlocklog_user` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `usersession` (
  `token` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `user_id` int NOT NULL,
  `channel` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  PRIMARY KEY (`token`),
  KEY `ix_usersession_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `vi_artifact` (
  `id` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `session_id` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `client_id` varchar(32) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `role` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `object_key` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `content_type` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `size_bytes` int NOT NULL,
  `sha256` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `timestamp_ms` int NULL,
  PRIMARY KEY (`id`),
  KEY `ix_vi_artifact_role` (`role`),
  KEY `ix_vi_artifact_session_id` (`session_id`),
  UNIQUE KEY `uq_vi_artifact_client` (`session_id`, `client_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `vi_artifact_session` (
  `id` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `user_id` int NOT NULL,
  `request_id` varchar(80) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_fingerprint` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `analysis_depth` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `purpose` varchar(20) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `manifest_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `manifest_fingerprint` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `reused_from_session_id` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `consumed_job_id` int NULL,
  `created_at` datetime NOT NULL,
  `expires_at` datetime NOT NULL,
  `completed_at` datetime NULL,
  `consumed_at` datetime NULL,
  PRIMARY KEY (`id`),
  KEY `ix_vi_artifact_session_consumed_job_id` (`consumed_job_id`),
  KEY `ix_vi_artifact_session_expires_at` (`expires_at`),
  KEY `ix_vi_artifact_session_manifest_fingerprint` (`manifest_fingerprint`),
  KEY `ix_vi_artifact_session_purpose` (`purpose`),
  KEY `ix_vi_artifact_session_source_fingerprint` (`source_fingerprint`),
  KEY `ix_vi_artifact_session_status` (`status`),
  KEY `ix_vi_artifact_session_user_id` (`user_id`),
  UNIQUE KEY `uq_vi_artifact_request` (`user_id`, `request_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `vi_attempt` (
  `id` int NOT NULL AUTO_INCREMENT,
  `job_id` int NOT NULL,
  `user_id` int NOT NULL,
  `attempt_no` int NOT NULL,
  `request_id` varchar(80) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_vi_attempt_job_id` (`job_id`),
  KEY `ix_vi_attempt_user_id` (`user_id`),
  UNIQUE KEY `uq_vi_attempt` (`job_id`, `attempt_no`),
  UNIQUE KEY `uq_vi_attempt_request` (`user_id`, `request_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `vi_job` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `request_id` varchar(80) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `task_kind` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `attempt_no` int NOT NULL,
  `visual_status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `asr_status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `ocr_status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `analysis_status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `visual_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `transcript_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `ocr_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `analysis_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `media_url` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `duration_ms` int NOT NULL,
  `title` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `error` varchar(300) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `cost` float NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  `expires_at` datetime NULL,
  PRIMARY KEY (`id`),
  KEY `ix_vi_job_created_at` (`created_at`),
  KEY `ix_vi_job_status` (`status`),
  KEY `ix_vi_job_task_kind` (`task_kind`),
  KEY `ix_vi_job_user_id` (`user_id`),
  UNIQUE KEY `uq_vi_job_request` (`user_id`, `request_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `vi_media_ref` (
  `file_id` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `user_id` int NOT NULL,
  `object_key` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `media_url` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `storage_kind` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `size` int NOT NULL,
  `duration_ms` int NULL,
  `created_at` datetime NOT NULL,
  `expires_at` datetime NOT NULL,
  `deleted` tinyint(1) NOT NULL,
  PRIMARY KEY (`file_id`),
  KEY `ix_vi_media_ref_expires_at` (`expires_at`),
  KEY `ix_vi_media_ref_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `vi_preparation` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `request_id` varchar(80) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `result_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `attachment_id` int NULL,
  `error` varchar(300) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_vi_preparation_status` (`status`),
  KEY `ix_vi_preparation_user_id` (`user_id`),
  UNIQUE KEY `uq_vi_prep_request` (`user_id`, `request_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `vi_quote` (
  `quote_id` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `user_id` int NOT NULL,
  `kind` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `task_kind` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `fingerprint` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `snapshot_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `expires_at` datetime NOT NULL,
  PRIMARY KEY (`quote_id`),
  KEY `ix_vi_quote_expires_at` (`expires_at`),
  KEY `ix_vi_quote_task_kind` (`task_kind`),
  KEY `ix_vi_quote_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `vi_stage` (
  `id` int NOT NULL AUTO_INCREMENT,
  `job_id` int NOT NULL,
  `attempt_no` int NOT NULL,
  `stage` varchar(20) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `wallet_txn_id` int NULL,
  `provider_task_id` varchar(150) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `result_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `usage_json` longtext COLLATE utf8mb4_0900_ai_ci NULL,
  `model` varchar(100) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `error` varchar(300) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `cost` float NOT NULL,
  `started_at` datetime NOT NULL,
  `finished_at` datetime NULL,
  PRIMARY KEY (`id`),
  KEY `ix_vi_stage_job_id` (`job_id`),
  UNIQUE KEY `uq_vi_stage` (`job_id`, `attempt_no`, `stage`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `voiceprofile` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `sample_oss_path` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `sample_url` text COLLATE utf8mb4_0900_ai_ci NULL,
  `voice_id` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `target_model` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `error` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_voiceprofile_status` (`status`),
  KEY `ix_voiceprofile_user_id` (`user_id`),
  KEY `ix_voiceprofile_voice_id` (`voice_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wallettransaction` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `username` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `biz` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `model` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `title` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `amount` float NOT NULL DEFAULT '0',
  `final_cost` float NOT NULL DEFAULT '0',
  `amount_comm` float NOT NULL DEFAULT '0',
  `amount_real` float NOT NULL DEFAULT '0',
  `status` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'pending',
  `task_ref` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `balance_after` float NOT NULL DEFAULT '0',
  `channel` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT 'desktop',
  `note` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `error` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `ix_wallettransaction_biz` (`biz`),
  KEY `ix_wallettransaction_created_at` (`created_at`),
  KEY `ix_wallettransaction_status` (`status`),
  KEY `ix_wallettransaction_task_ref` (`task_ref`),
  KEY `ix_wallettransaction_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `watermark_job` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `filename` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `size` bigint NOT NULL DEFAULT '0',
  `duration` double NOT NULL DEFAULT '0',
  `minutes` int NOT NULL DEFAULT '0',
  `mode` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT 'text',
  `regions` text COLLATE utf8mb4_0900_ai_ci NULL,
  `status` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT 'pending',
  `stage` varchar(24) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT 'uploaded',
  `source_key` varchar(512) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `job_ref` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `video_url` text COLLATE utf8mb4_0900_ai_ci NULL,
  `txn_id` int NOT NULL DEFAULT '0',
  `cost` double NOT NULL DEFAULT '0',
  `error` varchar(500) COLLATE utf8mb4_0900_ai_ci NOT NULL DEFAULT '',
  `created_at` datetime NULL,
  `updated_at` datetime NULL,
  PRIMARY KEY (`id`),
  KEY `ix_watermark_job_status` (`status`),
  KEY `ix_watermark_job_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wbblogger` (
  `id` int NOT NULL AUTO_INCREMENT,
  `category_id` int NOT NULL,
  `platform` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `home_url` varchar(1024) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `note` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_wbblogger_category_id` (`category_id`),
  KEY `ix_wbblogger_platform` (`platform`),
  KEY `ix_wbblogger_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wbcategory` (
  `id` int NOT NULL AUTO_INCREMENT,
  `platform` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `sort` int NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_wbcategory_platform` (`platform`),
  KEY `ix_wbcategory_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wbcreation` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `items_snapshot_json` text COLLATE utf8mb4_0900_ai_ci NULL,
  `mode` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `topic` varchar(200) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `extra_instruction` varchar(1000) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_wbcreation_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wbcreationversion` (
  `id` int NOT NULL AUTO_INCREMENT,
  `creation_id` int NOT NULL,
  `parent_id` int NULL,
  `template_key` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `style_id` int NULL,
  `instruction` varchar(500) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `content_json` text COLLATE utf8mb4_0900_ai_ci NULL,
  `model` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `total_tokens` int NOT NULL,
  `cost` float NOT NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_wbcreationversion_creation_id` (`creation_id`),
  KEY `ix_wbcreationversion_status` (`status`),
  KEY `ix_wbcreationversion_template_key` (`template_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wbitem` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `platform` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_url` varchar(1024) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `title` varchar(512) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `author_name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `cover_url` varchar(1024) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `content_text` text COLLATE utf8mb4_0900_ai_ci NULL,
  `text_status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `text_error` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `source_channel` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `duration_sec` float NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_wbitem_platform` (`platform`),
  KEY `ix_wbitem_source_channel` (`source_channel`),
  KEY `ix_wbitem_text_status` (`text_status`),
  KEY `ix_wbitem_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wbstylecard` (
  `id` int NOT NULL AUTO_INCREMENT,
  `blogger_id` int NOT NULL,
  `category_id` int NOT NULL,
  `platform` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `style_card_json` text COLLATE utf8mb4_0900_ai_ci NULL,
  `skill_prompt` text COLLATE utf8mb4_0900_ai_ci NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `sort` int NOT NULL,
  `sample_count` int NOT NULL,
  `model` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `cost` float NOT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_wbstylecard_blogger_id` (`blogger_id`),
  KEY `ix_wbstylecard_category_id` (`category_id`),
  KEY `ix_wbstylecard_platform` (`platform`),
  KEY `ix_wbstylecard_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wbstylesample` (
  `id` int NOT NULL AUTO_INCREMENT,
  `blogger_id` int NOT NULL,
  `title` varchar(512) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `content` text COLLATE utf8mb4_0900_ai_ci NULL,
  `source` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_wbstylesample_blogger_id` (`blogger_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wbtemplate` (
  `id` int NOT NULL AUTO_INCREMENT,
  `key` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `name` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `template_text` text COLLATE utf8mb4_0900_ai_ci NULL,
  `output_rules_json` text COLLATE utf8mb4_0900_ai_ci NULL,
  `status` varchar(255) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `sort` int NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_wbtemplate_key` (`key`),
  KEY `ix_wbtemplate_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wxmpuser` (
  `id` int unsigned NOT NULL AUTO_INCREMENT,
  `openid` varchar(64) COLLATE utf8mb4_unicode_ci NOT NULL,
  `unionid` varchar(64) COLLATE utf8mb4_unicode_ci NULL,
  `user_id` int unsigned NOT NULL,
  `phone` varchar(32) COLLATE utf8mb4_unicode_ci NOT NULL DEFAULT '',
  `created_at` datetime NOT NULL,
  `last_login_at` datetime NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `ix_wxmpuser_openid` (`openid`),
  KEY `ix_wxmpuser_unionid` (`unionid`),
  UNIQUE KEY `ix_wxmpuser_user_id` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `xpaycallbackreplay` (
  `id` int NOT NULL AUTO_INCREMENT,
  `signature` varchar(40) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `timestamp` varchar(20) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `nonce` varchar(128) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `method` varchar(8) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `body_sha256` varchar(64) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `status` varchar(16) COLLATE utf8mb4_0900_ai_ci NOT NULL,
  `created_at` datetime NOT NULL,
  PRIMARY KEY (`id`),
  KEY `ix_xpaycallbackreplay_created_at` (`created_at`),
  UNIQUE KEY `uk_xpay_callback_replay_request` (`signature`, `timestamp`, `nonce`, `method`),
  UNIQUE KEY `uk_xpay_callback_replay_triple` (`signature`, `timestamp`, `nonce`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

ALTER TABLE `hs_content_ai_analysis` ADD CONSTRAINT `hs_content_ai_analysis_ibfk_1` FOREIGN KEY (`content_id`) REFERENCES `hs_content` (`id`) ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE `hs_content_metric_snapshot` ADD CONSTRAINT `hs_content_metric_snapshot_ibfk_1` FOREIGN KEY (`content_id`) REFERENCES `hs_content` (`id`) ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE `hs_content_score_snapshot` ADD CONSTRAINT `hs_content_score_snapshot_ibfk_1` FOREIGN KEY (`content_id`) REFERENCES `hs_content` (`id`) ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE `hs_content_text` ADD CONSTRAINT `hs_content_text_ibfk_1` FOREIGN KEY (`content_id`) REFERENCES `hs_content` (`id`) ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE `hs_job_item` ADD CONSTRAINT `hs_job_item_ibfk_1` FOREIGN KEY (`job_run_id`) REFERENCES `hs_job_run` (`id`) ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE `hs_rewrite_result` ADD CONSTRAINT `hs_rewrite_result_ibfk_1` FOREIGN KEY (`rewrite_task_id`) REFERENCES `hs_rewrite_task` (`id`) ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE `hs_topic_ai_analysis` ADD CONSTRAINT `hs_topic_ai_analysis_ibfk_1` FOREIGN KEY (`topic_id`) REFERENCES `hs_topic` (`id`) ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE `hs_topic_content` ADD CONSTRAINT `hs_topic_content_ibfk_1` FOREIGN KEY (`topic_id`) REFERENCES `hs_topic` (`id`) ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE `hs_topic_content` ADD CONSTRAINT `hs_topic_content_ibfk_2` FOREIGN KEY (`content_id`) REFERENCES `hs_content` (`id`) ON UPDATE NO ACTION ON DELETE NO ACTION;
ALTER TABLE `hs_topic_metric_snapshot` ADD CONSTRAINT `hs_topic_metric_snapshot_ibfk_1` FOREIGN KEY (`topic_id`) REFERENCES `hs_topic` (`id`) ON UPDATE NO ACTION ON DELETE NO ACTION;
