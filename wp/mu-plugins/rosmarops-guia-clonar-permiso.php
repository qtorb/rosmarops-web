<?php
/**
 * Plugin Name: RosmarOps: «before cloning» guide, «without your permission» (one-time, per site)
 * Description: Once per site (EN /, ES /es/, CA /ca/), changes one sentence of the guide «Before you clone third-party subagents, skills and MCP servers», scheduled for 15-12-2026 11:00 Madrid: «and nothing leaves your computer.» becomes «and nothing leaves your computer without your permission.» (ES «y nada sale de tu ordenador sin tu permiso.», CA «i res no surt del teu ordinador sense el teu permís.»). Asked by Albert on 14-12, so that the sentence says the same as the program's promise. The blog drafts plugin never updates an existing post, hence this one. The post is found by slug and must be the only post at that slug, scheduled («future») or, if this runs late, published. The sentence must be there exactly once; otherwise the post is left alone and the log says why. Only post_content is written, by ID with $wpdb (no wp_update_post), so the title, excerpt, SEO fields, featured image, date and status stay as they are, and a scheduled post stays scheduled. The log also says whether the content now matches wp/drafts/<file> (by SHA-256, line endings and trailing newlines aside). Idempotent: a per-site option marks it done, with a lock. The log (ids, slugs, statuses, dates and hashes only) goes to the option rosmarops_clonar_permiso_log and to wp-content/rosmarops-private/clonar-permiso-<lang>.log, which the deploy reads over SFTP; the deploy then removes this file from the server. Versioned in qtorb/rosmarops-web; do not edit on the server.
 */

if (!defined('ABSPATH')) {
	exit;
}

const ROSMAROPS_CLONAR_DONE = 'rosmarops_clonar_permiso_done';
const ROSMAROPS_CLONAR_LOCK = 'rosmarops_clonar_permiso_lock';
const ROSMAROPS_CLONAR_LOG  = 'rosmarops_clonar_permiso_log';

/** The plan for one site, by its home URL, or null for any other site. «new» is the SHA-256 of the draft as changed. */
function rosmarops_clonar_plan($home_url) {
	$plans = [
		'https://rosmarops.com' => ['lang' => 'en', 'slug' => 'before-cloning-subagents-skills-mcp',
			'old' => 'and nothing leaves your computer.', 'new_sentence' => 'and nothing leaves your computer without your permission.',
			'new' => '930c5de8ccdf3c22df485c31228b45a04da65cd76ec5a9eeefd2ba1f44b2a99f'],
		'https://rosmarops.com/es' => ['lang' => 'es', 'slug' => 'antes-de-clonar-subagentes-skills-mcp',
			'old' => 'y nada sale de tu ordenador.', 'new_sentence' => 'y nada sale de tu ordenador sin tu permiso.',
			'new' => '4ade3858d70b4026b9e958ded13991c00cb00361bcc316be4a25091ad91a38e9'],
		'https://rosmarops.com/ca' => ['lang' => 'ca', 'slug' => 'abans-de-clonar-subagents-skills-mcp',
			'old' => 'i res no surt del teu ordinador.', 'new_sentence' => 'i res no surt del teu ordinador sense el teu permís.',
			'new' => '96b9c76370ef1a165ba952777de649de57f7a15a7847212ec16d97282d063de8'],
	];
	return $plans[rtrim((string) $home_url, '/')] ?? null;
}

/** SHA-256 of a text, with Windows line endings and trailing newlines set aside. */
function rosmarops_clonar_hash($s) {
	return hash('sha256', rtrim(str_replace("\r\n", "\n", (string) $s), "\n"));
}

/** Runs once on this site. Returns the log lines (also stored), or null when there is nothing to run here. */
function rosmarops_clonar_run() {
	$plan = rosmarops_clonar_plan(home_url());
	if ($plan === null || get_option(ROSMAROPS_CLONAR_DONE)) {
		return null;
	}
	if (!add_option(ROSMAROPS_CLONAR_LOCK, time(), '', false)) {
		if (time() - (int) get_option(ROSMAROPS_CLONAR_LOCK) < 600) {
			return null; // another request is running it
		}
		update_option(ROSMAROPS_CLONAR_LOCK, time(), false); // a run that died more than ten minutes ago: take over
	}
	global $wpdb;
	$slug = $plan['slug'];
	$log  = ['Before-cloning guide, «without your permission», site ' . $plan['lang'] . ', ' . gmdate('Y-m-d H:i:s') . ' UTC'];

	$found = get_posts(['name' => $slug, 'post_type' => ['post', 'page'], 'post_status' => ['future', 'draft', 'pending', 'publish', 'private', 'trash'], 'numberposts' => 2]);
	foreach ($found as $f) {
		$log[] = "post {$f->ID}: {$f->post_type} {$f->post_status} at {$f->post_name}, date {$f->post_date}";
	}
	$p = count($found) === 1 ? $found[0] : null;
	if (!$found) {
		$log[] = "skipped: no post at {$slug}";
	} elseif (!$p) {
		$log[] = "skipped: more than one post at {$slug}";
	} elseif ($p->post_type !== 'post' || !in_array($p->post_status, ['future', 'publish'], true)) {
		$log[] = "skipped: post {$p->ID} at {$slug} is not a scheduled or published post";
	} elseif (substr_count($p->post_content, $plan['new_sentence']) === 1 && substr_count($p->post_content, $plan['old']) === 0) {
		$log[] = "done: post {$p->ID} {$slug} already says «without your permission»; nothing written; {$p->post_status} for {$p->post_date}";
	} elseif (($n = substr_count($p->post_content, $plan['old'])) !== 1) {
		$log[] = "skipped: post {$p->ID} {$slug} has the sentence {$n} times; nothing written";
	} else {
		$html = str_replace($plan['old'], $plan['new_sentence'], $p->post_content);
		if ($wpdb->update($wpdb->posts, ['post_content' => $html], ['ID' => $p->ID]) === false) {
			$log[] = "failed: post {$p->ID} could not be written";
		} else {
			clean_post_cache($p->ID);
			$same = rosmarops_clonar_hash($html) === $plan['new'] ? 'matches the repository draft' : 'differs from the repository draft elsewhere (sha256 ' . rosmarops_clonar_hash($html) . ')';
			$log[] = "done: post {$p->ID} {$slug} says «without your permission»; {$same}; still {$p->post_status} for {$p->post_date}";
		}
	}

	update_option(ROSMAROPS_CLONAR_LOG, $log, false);
	update_option(ROSMAROPS_CLONAR_DONE, gmdate('c'), false);
	delete_option(ROSMAROPS_CLONAR_LOCK);
	$dir = WP_CONTENT_DIR . '/rosmarops-private';
	if (!is_dir($dir) && !@mkdir($dir, 0750)) {
		error_log('rosmarops-guia-clonar-permiso: cannot create ' . $dir);
		return $log;
	}
	if (!file_exists($dir . '/.htaccess')) {
		@file_put_contents($dir . '/.htaccess', "Require all denied\n");
	}
	@file_put_contents($dir . '/clonar-permiso-' . $plan['lang'] . '.log', implode("\n", $log) . "\n", FILE_APPEND);
	return $log;
}

add_action('wp_loaded', function () {
	if (wp_doing_ajax() || wp_doing_cron()) {
		return;
	}
	rosmarops_clonar_run();
});
