<?php
/**
 * Plugin Name: RosmarOps: AI agent map post without «safe» (GTM-247, one-time, per site)
 * Description: Once per site (EN /, ES /es/, CA /ca/), in the published post «The AI agent map» (EN 1241 ai-agent-map, ES 1233 mapa-agentes-ia, CA 85 mapa-agents-ia; published on 17-11), replaces one paragraph: «It doesn't say whether an agent is safe…» becomes «…whether an agent is good or bad…». The site does not say an agent is or is not safe. That rule was signed by Albert on 29-11 at 12:22 (qtorb/rosmarops-vigil docs/research/2026-11-29-mapa-pregunta-12-y-safe.md §1). It is the same text as b1.notice on the map page and line 64 of wp/drafts/mapa-agentes-<lang>.html. The post is found by slug and must be the only post at that slug, have the expected ID and be published. The old paragraph must appear exactly once in its content. Otherwise the post is left alone and the log says why. Only that paragraph changes, and only post_content is written, by ID with $wpdb (no wp_update_post), so the title, dates, status and everything else stay as they are. Idempotent: a per-site option marks it done, with a lock. The log (ids, slugs, statuses and dates only) goes to the option rosmarops_gtm247_log and to wp-content/rosmarops-private/gtm247-<lang>.log, which the deploy reads over SFTP; the deploy then removes this file from the server. Versioned in qtorb/rosmarops-web; do not edit on the server.
 */

if (!defined('ABSPATH')) {
	exit;
}

const ROSMAROPS_GTM247_DONE = 'rosmarops_gtm247_done';
const ROSMAROPS_GTM247_LOCK = 'rosmarops_gtm247_lock';
const ROSMAROPS_GTM247_LOG  = 'rosmarops_gtm247_log';

/** The plan for one site, by its home URL, or null for any other site: the post and its paragraph, before and after. */
function rosmarops_gtm247_plan($home_url) {
	$plans = [
		'https://rosmarops.com'    => ['lang' => 'en', 'id' => 1241, 'slug' => 'ai-agent-map',
			'old' => "<p>It doesn't say whether an agent is safe. It says how much it can do without you. What suits you depends on what you use it for.</p>",
			'new' => "<p>It doesn't say whether an agent is good or bad. It says how much it can do without you. What suits you depends on what you use it for.</p>"],
		'https://rosmarops.com/es' => ['lang' => 'es', 'id' => 1233, 'slug' => 'mapa-agentes-ia',
			'old' => '<p>No dice si un agente es seguro o no. Dice cuánto puede hacer sin ti. Lo que te conviene depende de para qué lo uses.</p>',
			'new' => '<p>No dice si un agente es bueno o malo. Dice cuánto puede hacer sin ti. Lo que te conviene depende de para qué lo uses.</p>'],
		'https://rosmarops.com/ca' => ['lang' => 'ca', 'id' => 85, 'slug' => 'mapa-agents-ia',
			'old' => '<p>No diu si un agent és segur o no. Diu quant pot fer sense tu. El que et convé depèn de per a què el facis servir.</p>',
			'new' => '<p>No diu si un agent és bo o dolent. Diu quant pot fer sense tu. El que et convé depèn de per a què el facis servir.</p>'],
	];
	return $plans[rtrim((string) $home_url, '/')] ?? null;
}

/** Runs once on this site. Returns the log lines (also stored), or null when there is nothing to run here. */
function rosmarops_gtm247_run() {
	$plan = rosmarops_gtm247_plan(home_url());
	if ($plan === null || get_option(ROSMAROPS_GTM247_DONE)) {
		return null;
	}
	if (!add_option(ROSMAROPS_GTM247_LOCK, time(), '', false)) {
		if (time() - (int) get_option(ROSMAROPS_GTM247_LOCK) < 600) {
			return null; // another request is running it
		}
		update_option(ROSMAROPS_GTM247_LOCK, time(), false); // a run that died more than ten minutes ago: take over
	}
	global $wpdb;
	$slug = $plan['slug'];
	$log  = ['GTM-247 AI agent map post without «safe», site ' . $plan['lang'] . ', ' . gmdate('Y-m-d H:i:s') . ' UTC'];

	$found = get_posts(['name' => $slug, 'post_type' => ['post', 'page'], 'post_status' => ['publish', 'future', 'draft', 'pending', 'private', 'trash'], 'numberposts' => 2]);
	foreach ($found as $f) {
		$log[] = "post {$f->ID}: {$f->post_type} {$f->post_status} at {$f->post_name}, date {$f->post_date}";
	}
	$p = count($found) === 1 ? $found[0] : null;
	$c = $p ? (string) $p->post_content : '';
	if (!$found) {
		$log[] = "skipped: no post at {$slug}";
	} elseif (!$p) {
		$log[] = "skipped: more than one post at {$slug}";
	} elseif ((int) $p->ID !== $plan['id']) {
		$log[] = "skipped: the post at {$slug} is {$p->ID}, not {$plan['id']}";
	} elseif ($p->post_type !== 'post' || $p->post_status !== 'publish') {
		$log[] = "skipped: post {$p->ID} at {$slug} is not a published post";
	} elseif (substr_count($c, $plan['new']) === 1 && substr_count($c, $plan['old']) === 0) {
		$log[] = "done: post {$p->ID} {$slug} already has the new paragraph; nothing written";
	} elseif (substr_count($c, $plan['old']) !== 1) {
		$log[] = "skipped: post {$p->ID} {$slug} has the old paragraph " . substr_count($c, $plan['old']) . ' times, not once; nothing written';
	} elseif ($wpdb->update($wpdb->posts, ['post_content' => str_replace($plan['old'], $plan['new'], $c)], ['ID' => $p->ID]) === false) {
		$log[] = "failed: post {$p->ID} could not be written";
	} else {
		clean_post_cache($p->ID);
		$log[] = "done: post {$p->ID} {$slug} has the new paragraph; still published on {$p->post_date}";
	}

	update_option(ROSMAROPS_GTM247_LOG, $log, false);
	update_option(ROSMAROPS_GTM247_DONE, gmdate('c'), false);
	delete_option(ROSMAROPS_GTM247_LOCK);
	$dir = WP_CONTENT_DIR . '/rosmarops-private';
	if (!is_dir($dir) && !@mkdir($dir, 0750)) {
		error_log('rosmarops-gtm247: cannot create ' . $dir);
		return $log;
	}
	if (!file_exists($dir . '/.htaccess')) {
		@file_put_contents($dir . '/.htaccess', "Require all denied\n");
	}
	@file_put_contents($dir . '/gtm247-' . $plan['lang'] . '.log', implode("\n", $log) . "\n", FILE_APPEND);
	return $log;
}

add_action('wp_loaded', function () {
	if (wp_doing_ajax() || wp_doing_cron()) {
		return;
	}
	rosmarops_gtm247_run();
});
