<?php
/**
 * Plugin Name: RosmarOps Umber Finch guide says «since 0.27» (GTM-316, one-time, per site)
 * Description: Once per site (EN /, ES /es/, CA /ca/), in the Umber Finch guide (scheduled for 29-12 at 09:00 Madrid), replaces the two sentences about «the next version» with the ones signed by Albert on 28-12 (GTM-316), because v0.27.0 is out. The drafts plugin creates a post once and never updates it, so changing wp/drafts/ alone does not reach the post. Only post_content is written (by ID, without wp_update_post, so the dates, the status and the schedule stay as they are). The post is left alone and logged if the slug matches no post or more than one, if it is neither scheduled nor published, or if each old sentence is not there exactly once. Idempotent: a per-site option marks it done, with a lock. The log (slugs and ids only) goes to the option rosmarops_gtm316_log and to wp-content/rosmarops-private/gtm316-<lang>.log, which the deploy reads over SFTP. Versioned in qtorb/rosmarops-web; do not edit on the server.
 */

if (!defined('ABSPATH')) {
	exit;
}

const ROSMAROPS_GTM316_DONE = 'rosmarops_gtm316_done';
const ROSMAROPS_GTM316_LOCK = 'rosmarops_gtm316_lock';
const ROSMAROPS_GTM316_LOG  = 'rosmarops_gtm316_log';

/** The plan for one site, by its home URL, or null for any other site. */
function rosmarops_gtm316_plan($home_url) {
	$plans = [
		'https://rosmarops.com' => ['lang' => 'en', 'slug' => 'claude-desktop-device-check-umber-finch', 'swap' => [
			'The next version will tell you whether' => 'Since version 0.27, out today, it tells you whether',
			'It will also tell you what' => 'It also tells you what',
		]],
		'https://rosmarops.com/es' => ['lang' => 'es', 'slug' => 'claude-desktop-comprobacion-de-dispositivo-umber-finch', 'swap' => [
			'La próxima versión te dirá si' => 'Desde la versión 0.27, publicada hoy, te dice si',
			'También te dirá qué envían' => 'También te dice qué envían',
		]],
		'https://rosmarops.com/ca' => ['lang' => 'ca', 'slug' => 'claude-desktop-comprovacio-de-dispositiu-umber-finch', 'swap' => [
			'La propera versió et dirà si' => 'Des de la versió 0.27, publicada avui, et diu si',
			'També et dirà què envien' => 'També et diu què envien',
		]],
	];
	return $plans[rtrim((string) $home_url, '/')] ?? null;
}

/** Runs once on this site. Returns the log lines (also stored), or null when there is nothing to run here. */
function rosmarops_gtm316_run() {
	$plan = rosmarops_gtm316_plan(home_url());
	if ($plan === null || get_option(ROSMAROPS_GTM316_DONE)) {
		return null;
	}
	if (!add_option(ROSMAROPS_GTM316_LOCK, time(), '', false)) {
		if (time() - (int) get_option(ROSMAROPS_GTM316_LOCK) < 600) {
			return null; // another request is running it
		}
		update_option(ROSMAROPS_GTM316_LOCK, time(), false); // a run that died more than ten minutes ago: take over
	}
	global $wpdb;
	$log = ['GTM-316 Umber Finch guide since 0.27, site ' . $plan['lang'] . ', ' . gmdate('Y-m-d H:i:s') . ' UTC'];
	$any = ['publish', 'draft', 'pending', 'future', 'private'];
	$found = get_posts(['name' => $plan['slug'], 'post_type' => 'post', 'post_status' => $any, 'numberposts' => 2]);
	if (count($found) !== 1) {
		$log[] = 'skipped: ' . count($found) . ' posts with slug ' . $plan['slug'] . ', 1 expected';
	} elseif (!in_array($found[0]->post_status, ['future', 'publish'], true)) {
		$log[] = "skipped: post {$found[0]->ID} is {$found[0]->post_status}, not future or publish; left as it is";
	} else {
		$id = (int) $found[0]->ID;
		$html = (string) $found[0]->post_content;
		$missing = array_filter(array_keys($plan['swap']), function ($old) use ($html) {
			return substr_count($html, $old) !== 1;
		});
		if ($missing) {
			$log[] = "skipped: post {$id} does not have each old sentence exactly once; left as it is";
		} else {
			$new = strtr($html, $plan['swap']);
			// Only this column: wp_update_post would move the modified date and run the content filters.
			if ($wpdb->update($wpdb->posts, ['post_content' => $new], ['ID' => $id]) !== 1) {
				$log[] = "failed: post {$id} could not be written";
			} else {
				clean_post_cache($id);
				$log[] = "done: post {$id} ({$found[0]->post_status}) says since 0.27";
			}
		}
	}
	update_option(ROSMAROPS_GTM316_LOG, $log, false);
	update_option(ROSMAROPS_GTM316_DONE, gmdate('c'), false);
	delete_option(ROSMAROPS_GTM316_LOCK);
	rosmarops_gtm316_write_log($plan['lang'], $log);
	return $log;
}

/** Writes the log to wp-content/rosmarops-private/ (closed to the web). */
function rosmarops_gtm316_write_log($lang, $log) {
	$dir = WP_CONTENT_DIR . '/rosmarops-private';
	if (!is_dir($dir) && !@mkdir($dir, 0750)) {
		error_log('rosmarops-gtm316: cannot create ' . $dir);
		return;
	}
	if (!file_exists($dir . '/.htaccess')) {
		@file_put_contents($dir . '/.htaccess', "Require all denied\n");
	}
	@file_put_contents($dir . "/gtm316-{$lang}.log", implode("\n", $log) . "\n");
}

add_action('wp_loaded', function () {
	if (wp_doing_ajax() || wp_doing_cron()) {
		return;
	}
	rosmarops_gtm316_run();
});
