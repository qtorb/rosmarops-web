<?php
/**
 * Plugin Name: RosmarOps: n8n notice post, the paragraph on the keys corrected (GTM-256, one-time, per site)
 * Description: Once per site (EN /, ES /es/, CA /ca/), replaces the content of the scheduled post «We told n8n about a result» (EN 1278 we-told-n8n-about-a-result, ES 1268 avisamos-a-n8n-de-un-resultado, CA 121 vam-avisar-n8n-dun-resultat; scheduled for 8-12-2026 07:00 UTC) with wp-content/mu-plugins/rosmarops-drafts/aviso-n8n-<lang>.html. That file changes only one paragraph, with the text signed by Albert on 30-11 16:37 (qtorb/rosmarops-vigil docs/research/2026-11-30-cto-80-decisiones-y-correcciones.md §3, texts in docs/briefs/GTM-256.md): the post said the agent does not receive the keys, which the code shows only for the HTTP Request tool. The blog drafts plugin never updates an existing post, and the GTM-246 plugin already did its one change, hence this one. The post is found by slug and must be the only post at that slug, have the expected ID, and still be scheduled («future»). Its content must be exactly what GTM-246 wrote (the «new» of GTM-246, logged as done on the three sites by the deploy of 30-11), and the new file exactly the signed version (both checked by SHA-256, line endings and trailing newlines aside). If anything differs the post is left alone and the log says what. Only post_content is written, by ID with $wpdb (no wp_update_post), so the title, excerpt, SEO fields, featured image, date and status stay as they are, and the post stays scheduled. Idempotent: a per-site option marks it done, with a lock. The log (ids, slugs, statuses, dates and hashes only) goes to the option rosmarops_gtm256_log and to wp-content/rosmarops-private/gtm256-<lang>.log, which the deploy reads over SFTP; the deploy then removes this file from the server. Versioned in qtorb/rosmarops-web; do not edit on the server.
 */

if (!defined('ABSPATH')) {
	exit;
}

const ROSMAROPS_GTM256_DONE = 'rosmarops_gtm256_done';
const ROSMAROPS_GTM256_LOCK = 'rosmarops_gtm256_lock';
const ROSMAROPS_GTM256_LOG  = 'rosmarops_gtm256_log';

/**
 * The plan for one site, by its home URL, or null for any other site. «old» is the SHA-256 of the post as GTM-246
 * left it (its «new»), «new» that of the version signed on 30-11.
 */
function rosmarops_gtm256_plan($home_url) {
	$plans = [
		'https://rosmarops.com'    => ['lang' => 'en', 'id' => 1278, 'slug' => 'we-told-n8n-about-a-result',
			'old' => '732e97584a9ab8b967f1ee60625394fd8596a8867a14cd1b74f26654d2af9ca0',
			'new' => '6b6756f40aee8c159bf1a11b301dfe42f725fc960c110f5739289a8d629a4f77'],
		'https://rosmarops.com/es' => ['lang' => 'es', 'id' => 1268, 'slug' => 'avisamos-a-n8n-de-un-resultado',
			'old' => 'ff3715496d253b1dc04ba666bc577a638d8b9933f275db3e50b8c325b6aa30ac',
			'new' => '0ed029c8fedb998231fdf069e482787882b4cf7b14389060e1b5ea427dca658c'],
		'https://rosmarops.com/ca' => ['lang' => 'ca', 'id' => 121, 'slug' => 'vam-avisar-n8n-dun-resultat',
			'old' => '7005cabae785322415f03ed1b49d79b91e586c38b3faecee77795f2013094722',
			'new' => '60379b68faca64f1437ba63b219fd3d25689e86b30cc615aa4ecb69ea2d07f96'],
	];
	return $plans[rtrim((string) $home_url, '/')] ?? null;
}

/** SHA-256 of a text, with Windows line endings and trailing newlines set aside. */
function rosmarops_gtm256_hash($s) {
	return hash('sha256', rtrim(str_replace("\r\n", "\n", (string) $s), "\n"));
}

/** The new content for a language, or a string saying what is wrong. */
function rosmarops_gtm256_text($plan) {
	$dir  = defined('ROSMAROPS_GTM256_DRAFTS') ? ROSMAROPS_GTM256_DRAFTS : __DIR__ . '/rosmarops-drafts'; // tests point it at wp/drafts
	$name = 'aviso-n8n-' . $plan['lang'] . '.html';
	$html = @file_get_contents("{$dir}/{$name}");
	if ($html === false || trim($html) === '') {
		return "{$name} missing or empty";
	}
	if (rosmarops_gtm256_hash($html) !== $plan['new']) {
		return "{$name} is not the signed version (sha256 " . rosmarops_gtm256_hash($html) . ')';
	}
	return ['html' => $html];
}

/** Runs once on this site. Returns the log lines (also stored), or null when there is nothing to run here. */
function rosmarops_gtm256_run() {
	$plan = rosmarops_gtm256_plan(home_url());
	if ($plan === null || get_option(ROSMAROPS_GTM256_DONE)) {
		return null;
	}
	if (!add_option(ROSMAROPS_GTM256_LOCK, time(), '', false)) {
		if (time() - (int) get_option(ROSMAROPS_GTM256_LOCK) < 600) {
			return null; // another request is running it
		}
		update_option(ROSMAROPS_GTM256_LOCK, time(), false); // a run that died more than ten minutes ago: take over
	}
	global $wpdb;
	$slug = $plan['slug'];
	$log  = ['GTM-256 n8n notice post, site ' . $plan['lang'] . ', ' . gmdate('Y-m-d H:i:s') . ' UTC'];

	$found = get_posts(['name' => $slug, 'post_type' => ['post', 'page'], 'post_status' => ['future', 'draft', 'pending', 'publish', 'private', 'trash'], 'numberposts' => 2]);
	foreach ($found as $f) {
		$log[] = "post {$f->ID}: {$f->post_type} {$f->post_status} at {$f->post_name}, date {$f->post_date}";
	}
	$p = count($found) === 1 ? $found[0] : null;
	$t = rosmarops_gtm256_text($plan);
	if (!$found) {
		$log[] = "skipped: no post at {$slug}";
	} elseif (!$p) {
		$log[] = "skipped: more than one post at {$slug}";
	} elseif ((int) $p->ID !== $plan['id']) {
		$log[] = "skipped: the post at {$slug} is {$p->ID}, not {$plan['id']}";
	} elseif ($p->post_type !== 'post' || $p->post_status !== 'future') {
		$log[] = "skipped: post {$p->ID} at {$slug} is not a scheduled post";
	} elseif (!is_array($t)) {
		$log[] = "skipped: {$t}";
	} elseif (rosmarops_gtm256_hash($p->post_content) === $plan['new']) {
		$log[] = "done: post {$p->ID} {$slug} already has the corrected paragraph; nothing written; still scheduled for {$p->post_date}";
	} elseif (rosmarops_gtm256_hash($p->post_content) !== $plan['old']) {
		$log[] = "skipped: post {$p->ID} {$slug} differs from what GTM-256 expects (sha256 " . rosmarops_gtm256_hash($p->post_content) . ', ' . strlen((string) $p->post_content) . ' bytes); nothing written';
	} elseif ($wpdb->update($wpdb->posts, ['post_content' => $t['html']], ['ID' => $p->ID]) === false) {
		$log[] = "failed: post {$p->ID} could not be written";
	} else {
		clean_post_cache($p->ID);
		$log[] = "done: post {$p->ID} {$slug} has the corrected paragraph; still scheduled for {$p->post_date}";
	}

	update_option(ROSMAROPS_GTM256_LOG, $log, false);
	update_option(ROSMAROPS_GTM256_DONE, gmdate('c'), false);
	delete_option(ROSMAROPS_GTM256_LOCK);
	$dir = WP_CONTENT_DIR . '/rosmarops-private';
	if (!is_dir($dir) && !@mkdir($dir, 0750)) {
		error_log('rosmarops-gtm256: cannot create ' . $dir);
		return $log;
	}
	if (!file_exists($dir . '/.htaccess')) {
		@file_put_contents($dir . '/.htaccess', "Require all denied\n");
	}
	@file_put_contents($dir . '/gtm256-' . $plan['lang'] . '.log', implode("\n", $log) . "\n", FILE_APPEND);
	return $log;
}

add_action('wp_loaded', function () {
	if (wp_doing_ajax() || wp_doing_cron()) {
		return;
	}
	rosmarops_gtm256_run();
});
