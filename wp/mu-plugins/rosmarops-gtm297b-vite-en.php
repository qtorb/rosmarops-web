<?php
/**
 * Plugin Name: RosmarOps: the English Vite guide compared with its repository draft, and made equal if its text differs (one-time)
 * Description: Once, on the English site only. The log of rosmarops-gtm297-vite.php said on 15-12 that the scheduled post 1315, «Your dev server can hand over your agent's session» (16-12 18:00 Madrid), differs from its repository draft, and a scheduled post cannot be read from outside. This compares them and logs each difference. Signed by Albert on 15-12 (GTM-297, block 456): if only the format differs (spaces, line breaks, typographic quotes, attributes or comments of the editor), nothing is written; if any visible text, link, image or code differs, the post's content becomes the draft's, and the previous content is kept in the option rosmarops_gtm297b_before and in wp-content/rosmarops-private/gtm297b-before.html, which the deploy does not read. The title, excerpt, featured image, category, tags, date and last edit are compared or logged, never written. The post must be 1315 at its slug, the only one there, scheduled («future») or, if this runs late, published; and the draft on the server must be the one this was made for (SHA-256). Only post_content is written, by ID with $wpdb (no wp_update_post), so the post stays scheduled. Idempotent: an option marks it done, with a lock. The log goes to the option rosmarops_gtm297b_log and to wp-content/rosmarops-private/gtm297b-en.log, which the deploy reads over SFTP; the deploy then removes this file from the server. Versioned in qtorb/rosmarops-web; do not edit on the server.
 */

if (!defined('ABSPATH')) {
	exit;
}

const ROSMAROPS_GTM297B_DONE   = 'rosmarops_gtm297b_done';
const ROSMAROPS_GTM297B_LOCK   = 'rosmarops_gtm297b_lock';
const ROSMAROPS_GTM297B_LOG    = 'rosmarops_gtm297b_log';
const ROSMAROPS_GTM297B_BEFORE = 'rosmarops_gtm297b_before';
const ROSMAROPS_GTM297B_HOME   = 'https://rosmarops.com';
const ROSMAROPS_GTM297B_ID     = 1315;
const ROSMAROPS_GTM297B_DRAFT  = 'vite-dev-server-agent-sessions-en';
const ROSMAROPS_GTM297B_SHA    = '7b20629acb2b62fc56a9524678d2c0f5ec56a05567a41f9e60205038d149dbb1';

/** Folder with the repository drafts (deployed next to this file). */
function rosmarops_gtm297b_dir() {
	return defined('ROSMAROPS_DRAFTS_DIR') ? ROSMAROPS_DRAFTS_DIR : __DIR__ . '/rosmarops-drafts';
}

/** SHA-256 of a text, with Windows line endings and trailing newlines set aside. */
function rosmarops_gtm297b_hash($s) {
	return hash('sha256', rtrim(str_replace("\r\n", "\n", (string) $s), "\n"));
}

/** What a reader gets, one line per paragraph, heading or list item: text, `code`, and [addresses] of links and media. */
function rosmarops_gtm297b_visible($html) {
	$s = preg_replace('/<!--.*?-->/s', '', (string) $html);
	$s = preg_replace('/\s+/u', ' ', $s);
	$s = preg_replace('/<(h[1-6])\b[^>]*>/i', "\n$1: ", $s);
	$s = preg_replace('/<(ol|ul)\b[^>]*>/i', "\n$1:\n", $s);
	$s = preg_replace('/<li\b[^>]*>/i', "\n- ", $s);
	$s = preg_replace('/<\/?(p|div|figure|figcaption|blockquote|pre|table|tr|br|hr)\b[^>]*>|<\/(h[1-6]|li|ol|ul)>/i', "\n", $s);
	$s = preg_replace('/<\/?code\b[^>]*>/i', '`', $s);
	$s = preg_replace('/<[a-z][^>]*\s(?:href|src)\s*=\s*["\']([^"\']*)["\'][^>]*>/i', '[$1]', $s);
	$s = html_entity_decode(strip_tags($s), ENT_QUOTES | ENT_HTML5, 'UTF-8');
	$s = str_replace(["\u{2018}", "\u{2019}", "\u{201C}", "\u{201D}", "\u{00A0}"], ["'", "'", '"', '"', ' '], $s);
	$out = [];
	foreach (explode("\n", $s) as $line) {
		$line = trim(preg_replace('/ +/', ' ', $line));
		if ($line !== '') {
			$out[] = $line;
		}
	}
	return $out;
}

/** The differences between two lists of lines (longest common subsequence), as log lines. */
function rosmarops_gtm297b_diff($draft, $wp) {
	$n = count($draft);
	$m = count($wp);
	$l = array_fill(0, $n + 1, array_fill(0, $m + 1, 0));
	for ($i = $n - 1; $i >= 0; $i--) {
		for ($j = $m - 1; $j >= 0; $j--) {
			$l[$i][$j] = $draft[$i] === $wp[$j] ? $l[$i + 1][$j + 1] + 1 : max($l[$i + 1][$j], $l[$i][$j + 1]);
		}
	}
	$out = [];
	for ($i = $j = 0; $i < $n || $j < $m;) {
		if ($i < $n && $j < $m && $draft[$i] === $wp[$j]) {
			$i++;
			$j++;
		} elseif ($j >= $m || ($i < $n && $l[$i + 1][$j] >= $l[$i][$j + 1])) {
			$out[] = 'diff: draft line ' . ($i + 1) . ': ' . $draft[$i++];
		} else {
			$out[] = 'diff: WordPress line ' . ($j + 1) . ': ' . $wp[$j++];
		}
	}
	return $out;
}

/** The fields around the content: compared with the draft's JSON and only logged. */
function rosmarops_gtm297b_fields($p, $d) {
	$log = [];
	foreach (['title' => $p->post_title, 'excerpt' => $p->post_excerpt] as $k => $v) {
		$log[] = "{$k}: " . ($v === $d[$k] ? 'as the draft' : "differs, WordPress has: {$v}");
	}
	foreach (['category' => [$d['category']], 'post_tag' => array_keys($d['tags'])] as $tax => $want) {
		$have  = wp_get_post_terms($p->ID, $tax, ['fields' => 'slugs']);
		$have  = is_array($have) ? $have : [];
		sort($have);
		sort($want);
		$log[] = "{$tax}: " . ($have === $want ? 'as the draft' : 'differs, WordPress has') . ' (' . implode(', ', $have) . ')';
	}
	$img   = (int) get_post_thumbnail_id($p->ID);
	$file  = $img ? basename((string) get_attached_file($img)) : 'none';
	$alt   = $img ? (string) get_post_meta($img, '_wp_attachment_image_alt', true) : '';
	$log[] = "featured image: attachment {$img}, {$file}" . ($file === $d['image'] ? ', as the draft' : ", the draft has {$d['image']}") . '; alt ' . ($alt === $d['alt'] ? 'as the draft' : "differs, WordPress has: {$alt}");
	$at    = gmdate('Y-m-d H:i:s', strtotime($d['publish_at']));
	$log[] = "date: {$p->post_date_gmt} UTC, " . ($p->post_date_gmt === $at ? 'as the draft' : "the draft has {$at} UTC");
	$log[] = "last saved in WordPress: {$p->post_modified_gmt} UTC, by user " . ((int) get_post_meta($p->ID, '_edit_last', true) ?: 'none (not saved from the editor)');
	return $log;
}

/** Compares the post with its draft and, only if what a reader gets differs, makes the content equal. Returns log lines. */
function rosmarops_gtm297b_post() {
	global $wpdb;
	$base = rosmarops_gtm297b_dir() . '/' . ROSMAROPS_GTM297B_DRAFT;
	$html = is_file($base . '.html') ? (string) file_get_contents($base . '.html') : '';
	$d    = is_file($base . '.json') ? json_decode((string) file_get_contents($base . '.json'), true) : null;
	if (!is_array($d) || rosmarops_gtm297b_hash($html) !== ROSMAROPS_GTM297B_SHA) {
		return ['skipped: the draft on the server is not the one this was made for; nothing written'];
	}
	$found = get_posts(['name' => $d['slug'], 'post_type' => ['post', 'page'], 'post_status' => ['future', 'draft', 'pending', 'publish', 'private', 'trash'], 'numberposts' => 2]);
	if (count($found) !== 1 || $found[0]->ID !== ROSMAROPS_GTM297B_ID) {
		return ["skipped: post " . ROSMAROPS_GTM297B_ID . " is not the only one at {$d['slug']}; nothing written"];
	}
	$p     = $found[0];
	$where = "post {$p->ID} {$d['slug']} ({$p->post_status} for {$p->post_date})";
	if ($p->post_type !== 'post' || !in_array($p->post_status, ['future', 'publish'], true)) {
		return ["skipped: {$where} is not a scheduled or published post; nothing written"];
	}
	$log  = rosmarops_gtm297b_fields($p, $d);
	$hash = rosmarops_gtm297b_hash($p->post_content);
	if ($hash === ROSMAROPS_GTM297B_SHA) {
		return array_merge($log, ["done: {$where} already matches the repository draft; nothing written"]);
	}
	$diff = rosmarops_gtm297b_diff(rosmarops_gtm297b_visible($html), rosmarops_gtm297b_visible($p->post_content));
	if (!$diff) {
		return array_merge($log, ["done: {$where} differs from the repository draft only in format (sha256 {$hash}); nothing written"]);
	}
	$log = array_merge($log, $diff);
	update_option(ROSMAROPS_GTM297B_BEFORE, $p->post_content, false);
	if (get_option(ROSMAROPS_GTM297B_BEFORE) !== $p->post_content) {
		return array_merge($log, ["failed: the previous content of {$where} could not be kept; nothing written"]);
	}
	if ($wpdb->update($wpdb->posts, ['post_content' => $html], ['ID' => $p->ID]) === false) {
		return array_merge($log, ["failed: {$where} could not be written"]);
	}
	clean_post_cache($p->ID);
	return array_merge($log, ["done: {$where} had " . count($diff) . ' different lines; its content is now the repository draft']);
}

/** Runs once on the English site. Returns the log lines (also stored), or null when there is nothing to run here. */
function rosmarops_gtm297b_run() {
	if (rtrim((string) home_url(), '/') !== ROSMAROPS_GTM297B_HOME || get_option(ROSMAROPS_GTM297B_DONE)) {
		return null;
	}
	if (!add_option(ROSMAROPS_GTM297B_LOCK, time(), '', false)) {
		if (time() - (int) get_option(ROSMAROPS_GTM297B_LOCK) < 600) {
			return null; // another request is running it
		}
		update_option(ROSMAROPS_GTM297B_LOCK, time(), false); // a run that died more than ten minutes ago: take over
	}
	$log = array_merge(['Vite guide, English post compared with its draft, ' . gmdate('Y-m-d H:i:s') . ' UTC'], rosmarops_gtm297b_post());
	update_option(ROSMAROPS_GTM297B_LOG, $log, false);
	update_option(ROSMAROPS_GTM297B_DONE, gmdate('c'), false);
	delete_option(ROSMAROPS_GTM297B_LOCK);
	$dir = WP_CONTENT_DIR . '/rosmarops-private';
	if (!is_dir($dir) && !@mkdir($dir, 0750)) {
		error_log('rosmarops-gtm297b-vite-en: cannot create ' . $dir);
		return $log;
	}
	if (!file_exists($dir . '/.htaccess')) {
		@file_put_contents($dir . '/.htaccess', "Require all denied\n");
	}
	$before = get_option(ROSMAROPS_GTM297B_BEFORE);
	if (is_string($before)) {
		@file_put_contents($dir . '/gtm297b-before.html', $before);
	}
	@file_put_contents($dir . '/gtm297b-en.log', implode("\n", $log) . "\n", FILE_APPEND);
	return $log;
}

add_action('wp_loaded', function () {
	if (wp_doing_ajax() || wp_doing_cron()) {
		return;
	}
	rosmarops_gtm297b_run();
});
