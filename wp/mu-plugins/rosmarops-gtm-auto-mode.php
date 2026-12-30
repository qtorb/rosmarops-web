<?php
/**
 * Plugin Name: RosmarOps auto mode post answers «what is auto mode» (GTM auto mode, one-time, per site)
 * Description: Once per site (EN /, ES /es/, CA /ca/), in the Claude Code auto mode post, sets the H1 (post_title), The SEO Framework title (_genesis_title) and description (_genesis_description), and adds one opening paragraph, with a link to the official docs, right before the paragraph that starts «Of what RosmarOps found…» (or its ES/CA version). Texts literal, signed by Albert on 30-12-2026 after the product advisor's corrections. The slug stays. post_modified moves to now, so dateModified ends after datePublished. The post is left alone and logged if the slug matches no post or more than one, if it is not published, if its H1 is not the expected old one, or if the anchor paragraph is not there exactly once. Idempotent: a per-site option marks it done, with a lock. The log (ids, slugs and texts before and after) goes to the option rosmarops_gtmauto_log and to wp-content/rosmarops-private/gtmauto-<lang>.log, which the deploy reads over SFTP. Versioned in qtorb/rosmarops-web; do not edit on the server.
 */

if (!defined('ABSPATH')) {
	exit;
}

const ROSMAROPS_GTMAUTO_DONE = 'rosmarops_gtmauto_done';
const ROSMAROPS_GTMAUTO_LOCK = 'rosmarops_gtmauto_lock';
const ROSMAROPS_GTMAUTO_LOG  = 'rosmarops_gtmauto_log';
const ROSMAROPS_GTMAUTO_DOCS = 'https://code.claude.com/docs/en/permission-modes';

/** The plan for one site, by its home URL, or null for any other site. */
function rosmarops_gtmauto_plan($home_url) {
	$plans = [
		'https://rosmarops.com' => [
			'lang' => 'en', 'slug' => 'claude-code-auto-mode-what-it-can-read',
			'old_title' => "Claude Code's auto mode: what it changes about what your agent can read",
			'title' => 'What is auto mode in Claude Code, and what can it read?',
			'description' => 'In auto mode, Claude Code approves reads and project edits by itself, and a classifier model reviews the rest. What it can reach and how to narrow it.',
			'anchor' => 'Of what RosmarOps found on my machine',
			'link_text' => 'permission mode',
			'paragraph' => 'Auto mode is a Claude Code permission mode in which the agent works without asking you first. Reads, and edits inside your working folder (except protected paths), are approved automatically, and almost everything else is decided by a classifier, a separate AI model that reviews each action before it runs. Since version 2.1.283, it is the mode interactive terminal and VS Code sessions start in, unless your settings or your organization turn it off.',
		],
		'https://rosmarops.com/es' => [
			'lang' => 'es', 'slug' => 'modo-auto-claude-code-que-puede-leer',
			'old_title' => 'El modo auto de Claude Code: qué cambia en lo que tu agente puede leer',
			'title' => 'Qué es el modo auto de Claude Code y qué puede leer',
			'description' => 'En modo auto, Claude Code aprueba por su cuenta lecturas y ediciones del proyecto; un modelo clasificador revisa el resto. Qué alcanza y cómo acotarlo.',
			'anchor' => 'De lo que RosmarOps encontró en mi máquina',
			'link_text' => 'modo de permisos',
			'paragraph' => 'El modo auto es un modo de permisos de Claude Code en el que el agente trabaja sin preguntarte antes. Las lecturas, y las ediciones dentro de tu carpeta de trabajo (salvo las rutas protegidas), se aprueban solas, y casi todo lo demás lo decide un clasificador, otro modelo de IA que revisa cada acción antes de ejecutarla. Desde la versión 2.1.283 es el modo con el que arrancan las sesiones interactivas en la terminal y en VS Code, salvo que tus ajustes o tu organización lo desactiven.',
		],
		'https://rosmarops.com/ca' => [
			'lang' => 'ca', 'slug' => 'mode-auto-claude-code-que-pot-llegir',
			'old_title' => 'El mode auto de Claude Code: què canvia en el que el teu agent pot llegir',
			'title' => 'Què és el mode auto de Claude Code i què pot llegir',
			'description' => 'En mode auto, Claude Code aprova pel seu compte lectures i edicions del projecte; un model classificador revisa la resta. Què abasta i com acotar-ho.',
			'anchor' => 'Del que RosmarOps va trobar a la meva màquina',
			'link_text' => 'mode de permisos',
			'paragraph' => "El mode auto és un mode de permisos de Claude Code en què l'agent treballa sense preguntar-te abans. Les lectures, i les edicions dins de la teva carpeta de treball (excepte les rutes protegides), s'aproven soles, i gairebé tota la resta la decideix un classificador, un altre model d'IA que revisa cada acció abans d'executar-la. Des de la versió 2.1.283 és el mode amb què arrenquen les sessions interactives al terminal i a VS Code, tret que la teva configuració o la teva organització el desactivin.",
		],
	];
	return $plans[rtrim((string) $home_url, '/')] ?? null;
}

/** Curly and straight apostrophes, and HTML entities, compare as the same. */
function rosmarops_gtmauto_norm($s) {
	return str_replace(["\u{2019}", '&#8217;', '&#039;', '&rsquo;'], "'", (string) $s);
}

/** The new paragraph as a block, with its first link. */
function rosmarops_gtmauto_block($plan) {
	$text = esc_html($plan['paragraph']);
	$link = '<a href="' . ROSMAROPS_GTMAUTO_DOCS . '">' . esc_html($plan['link_text']) . '</a>';
	$pos = strpos($text, esc_html($plan['link_text']));
	$text = substr_replace($text, $link, $pos, strlen(esc_html($plan['link_text'])));
	return "<!-- wp:paragraph -->\n<p>" . $text . "</p>\n<!-- /wp:paragraph -->\n\n";
}

/** Content with the block inserted before the anchor paragraph, or null if the anchor is not there exactly once. */
function rosmarops_gtmauto_insert($html, $plan) {
	if (substr_count($html, $plan['anchor']) !== 1 || strpos($html, ROSMAROPS_GTMAUTO_DOCS) !== false) {
		return null;
	}
	$at = strpos($html, $plan['anchor']);
	$start = strrpos(substr($html, 0, $at), '<!-- wp:paragraph');
	if ($start === false) {
		$start = strrpos(substr($html, 0, $at), '<p');
	}
	if ($start === false) {
		return null;
	}
	return substr($html, 0, $start) . rosmarops_gtmauto_block($plan) . substr($html, $start);
}

/** Runs once on this site. Returns the log lines (also stored), or null when there is nothing to run here. */
function rosmarops_gtmauto_run() {
	$plan = rosmarops_gtmauto_plan(home_url());
	if ($plan === null || get_option(ROSMAROPS_GTMAUTO_DONE)) {
		return null;
	}
	if (!add_option(ROSMAROPS_GTMAUTO_LOCK, time(), '', false)) {
		if (time() - (int) get_option(ROSMAROPS_GTMAUTO_LOCK) < 600) {
			return null; // another request is running it
		}
		update_option(ROSMAROPS_GTMAUTO_LOCK, time(), false); // a run that died more than ten minutes ago: take over
	}
	global $wpdb;
	$log = ['GTM auto mode post, site ' . $plan['lang'] . ', ' . gmdate('Y-m-d H:i:s') . ' UTC'];
	$any = ['publish', 'draft', 'pending', 'future', 'private'];
	$found = get_posts(['name' => $plan['slug'], 'post_type' => 'post', 'post_status' => $any, 'numberposts' => 2]);
	if (count($found) !== 1) {
		$log[] = 'skipped: ' . count($found) . ' posts with slug ' . $plan['slug'] . ', 1 expected';
	} elseif ($found[0]->post_status !== 'publish') {
		$log[] = "skipped: post {$found[0]->ID} is {$found[0]->post_status}, not publish; left as it is";
	} elseif (rosmarops_gtmauto_norm($found[0]->post_title) !== rosmarops_gtmauto_norm($plan['old_title'])) {
		$log[] = "skipped: post {$found[0]->ID} H1 is not the expected old one; left as it is";
	} else {
		$id = (int) $found[0]->ID;
		$new = rosmarops_gtmauto_insert((string) $found[0]->post_content, $plan);
		if ($new === null) {
			$log[] = "skipped: post {$id} does not have the anchor paragraph exactly once, or already links the docs; left as it is";
		} else {
			$log[] = "post {$id} {$plan['slug']}";
			$log[] = 'H1 before: ' . $found[0]->post_title;
			$log[] = 'title before: ' . (string) get_post_meta($id, '_genesis_title', true);
			$log[] = 'description before: ' . (string) get_post_meta($id, '_genesis_description', true);
			$data = ['post_title' => $plan['title'], 'post_content' => $new,
				'post_modified' => current_time('mysql'), 'post_modified_gmt' => current_time('mysql', true)];
			if ($wpdb->update($wpdb->posts, $data, ['ID' => $id]) !== 1) {
				$log[] = "failed: post {$id} could not be written";
			} else {
				update_post_meta($id, '_genesis_title', $plan['title']);
				update_post_meta($id, '_genesis_description', $plan['description']);
				clean_post_cache($id);
				$log[] = 'H1 and title now: ' . $plan['title'];
				$log[] = 'description now: ' . $plan['description'];
				$log[] = "done: post {$id} has the new H1, Google title, description and opening paragraph";
			}
		}
	}
	update_option(ROSMAROPS_GTMAUTO_LOG, $log, false);
	update_option(ROSMAROPS_GTMAUTO_DONE, gmdate('c'), false);
	delete_option(ROSMAROPS_GTMAUTO_LOCK);
	rosmarops_gtmauto_write_log($plan['lang'], $log);
	return $log;
}

/** Writes the log to wp-content/rosmarops-private/ (closed to the web). */
function rosmarops_gtmauto_write_log($lang, $log) {
	$dir = WP_CONTENT_DIR . '/rosmarops-private';
	if (!is_dir($dir) && !@mkdir($dir, 0750)) {
		error_log('rosmarops-gtmauto: cannot create ' . $dir);
		return;
	}
	if (!file_exists($dir . '/.htaccess')) {
		@file_put_contents($dir . '/.htaccess', "Require all denied\n");
	}
	@file_put_contents($dir . "/gtmauto-{$lang}.log", implode("\n", $log) . "\n");
}

add_action('wp_loaded', function () {
	if (wp_doing_ajax() || wp_doing_cron()) {
		return;
	}
	rosmarops_gtmauto_run();
});
