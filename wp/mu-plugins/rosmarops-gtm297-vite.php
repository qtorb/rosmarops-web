<?php
/**
 * Plugin Name: RosmarOps: the Vite guide, already scheduled, says that Lupovis described the malware (one-time, per site)
 * Description: Once per site (EN /, ES /es/, CA /ca/), corrects one sentence of «Your dev server can hand over your agent's session» (16-12 18:00 Madrid), which the blog drafts plugin created as a scheduled post on 15-12 and never updates: Lupovis, the security company, described the malware (it did not publish it). Signed by Albert on 15-12 (GTM-297, correction). The post is found by slug and must be the only one there, scheduled («future») or, if this runs late, published. The old sentence must be there exactly once; otherwise nothing is written and the log says why. Only post_content is written, by ID with $wpdb (no wp_update_post), so the title, excerpt, SEO fields, featured image, date and status stay as they are. The log says whether the post now matches its repository draft (by SHA-256, line endings and trailing newlines aside). Idempotent: a per-site option marks it done, with a lock. The log goes to the option rosmarops_gtm297_log and to wp-content/rosmarops-private/gtm297-<lang>.log, which the deploy reads over SFTP; the deploy then removes this file from the server. Versioned in qtorb/rosmarops-web; do not edit on the server.
 */

if (!defined('ABSPATH')) {
	exit;
}

const ROSMAROPS_GTM297_DONE = 'rosmarops_gtm297_done';
const ROSMAROPS_GTM297_LOCK = 'rosmarops_gtm297_lock';
const ROSMAROPS_GTM297_LOG  = 'rosmarops_gtm297_log';

/** The plan for one site, by its home URL, or null for any other site. «draft» is the SHA-256 of the repository draft. */
function rosmarops_gtm297_plan($home_url) {
	$plans = [
		'https://rosmarops.com' => ['lang' => 'en', 'slug' => 'vite-dev-server-agent-sessions',
			'draft' => '7b20629acb2b62fc56a9524678d2c0f5ec56a05567a41f9e60205038d149dbb1',
			'edits' => [
				['old' => 'On 13 December, Lupovis published malware that gets in through this bug.',
					'new' => 'On 13 December, the security company Lupovis described malware that gets in through this bug.'],
			]],
		'https://rosmarops.com/es' => ['lang' => 'es', 'slug' => 'servidor-vite-sesiones-de-agentes',
			'draft' => '21c36391c6ce99a38cdbb58e0ca1e34dcfc63ed8e12c0460a25e031b74eae048',
			'edits' => [
				['old' => 'El 13 de diciembre, Lupovis publicó un programa malicioso que entra por este fallo.',
					'new' => 'El 13 de diciembre, la empresa de seguridad Lupovis describió un programa malicioso que entra por este fallo.'],
			]],
		'https://rosmarops.com/ca' => ['lang' => 'ca', 'slug' => 'servidor-vite-sessions-d-agents',
			'draft' => '4b91b9fe8d0ec030bfccfd981f9499d5a5262f01fb86888fa0da84eb6bdbb527',
			'edits' => [
				['old' => 'El 13 de desembre, Lupovis va publicar un programa maliciós que entra per aquest error.',
					'new' => 'El 13 de desembre, l\'empresa de seguretat Lupovis va descriure un programa maliciós que entra per aquest error.'],
			]],
	];
	return $plans[rtrim((string) $home_url, '/')] ?? null;
}

/** SHA-256 of a text, with Windows line endings and trailing newlines set aside. */
function rosmarops_gtm297_hash($s) {
	return hash('sha256', rtrim(str_replace("\r\n", "\n", (string) $s), "\n"));
}

/** Makes the edit in the post, or nothing. Returns a log line. */
function rosmarops_gtm297_post($plan) {
	global $wpdb;
	$slug  = $plan['slug'];
	$found = get_posts(['name' => $slug, 'post_type' => ['post', 'page'], 'post_status' => ['future', 'draft', 'pending', 'publish', 'private', 'trash'], 'numberposts' => 2]);
	if (count($found) !== 1) {
		return 'skipped: ' . ($found ? 'more than one post' : 'no post') . " at {$slug}";
	}
	$p     = $found[0];
	$where = "post {$p->ID} {$slug} ({$p->post_status} for {$p->post_date})";
	if ($p->post_type !== 'post' || !in_array($p->post_status, ['future', 'publish'], true)) {
		return "skipped: {$where} is not a scheduled or published post";
	}
	if (rosmarops_gtm297_hash($p->post_content) === $plan['draft']) {
		return "done: {$where} already matches the repository draft; nothing written";
	}
	$html = $p->post_content;
	foreach ($plan['edits'] as $i => $e) {
		$n = substr_count($html, $e['old']);
		if ($n !== 1) {
			return "skipped: {$where} has old text " . ($i + 1) . " {$n} times; nothing written";
		}
		$html = str_replace($e['old'], $e['new'], $html);
	}
	if ($wpdb->update($wpdb->posts, ['post_content' => $html], ['ID' => $p->ID]) === false) {
		return "failed: {$where} could not be written";
	}
	clean_post_cache($p->ID);
	$hash = rosmarops_gtm297_hash($html);
	return "done: {$where} corrected; " . ($hash === $plan['draft'] ? 'matches the repository draft' : "differs from the repository draft elsewhere (sha256 {$hash})");
}

/** Runs once on this site. Returns the log lines (also stored), or null when there is nothing to run here. */
function rosmarops_gtm297_run() {
	$plan = rosmarops_gtm297_plan(home_url());
	if ($plan === null || get_option(ROSMAROPS_GTM297_DONE)) {
		return null;
	}
	if (!add_option(ROSMAROPS_GTM297_LOCK, time(), '', false)) {
		if (time() - (int) get_option(ROSMAROPS_GTM297_LOCK) < 600) {
			return null; // another request is running it
		}
		update_option(ROSMAROPS_GTM297_LOCK, time(), false); // a run that died more than ten minutes ago: take over
	}
	$log = ['Vite guide, the Lupovis sentence, site ' . $plan['lang'] . ', ' . gmdate('Y-m-d H:i:s') . ' UTC', rosmarops_gtm297_post($plan)];
	update_option(ROSMAROPS_GTM297_LOG, $log, false);
	update_option(ROSMAROPS_GTM297_DONE, gmdate('c'), false);
	delete_option(ROSMAROPS_GTM297_LOCK);
	$dir = WP_CONTENT_DIR . '/rosmarops-private';
	if (!is_dir($dir) && !@mkdir($dir, 0750)) {
		error_log('rosmarops-gtm297-vite: cannot create ' . $dir);
		return $log;
	}
	if (!file_exists($dir . '/.htaccess')) {
		@file_put_contents($dir . '/.htaccess', "Require all denied\n");
	}
	@file_put_contents($dir . '/gtm297-' . $plan['lang'] . '.log', implode("\n", $log) . "\n", FILE_APPEND);
	return $log;
}

add_action('wp_loaded', function () {
	if (wp_doing_ajax() || wp_doing_cron()) {
		return;
	}
	rosmarops_gtm297_run();
});
