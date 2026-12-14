<?php
/**
 * Plugin Name: RosmarOps: usage statistics on by default from 0.24.0, the texts WordPress serves (GTM-294, one-time, per site)
 * Description: Once per site (EN /, ES /es/, CA /ca/), changes what WordPress serves so that it says what version 0.24.0 does: usage statistics are on by default, after a notice shown once, and can be turned off; results and the problem list still leave only with permission; keys never leave. Texts signed by Albert on 14-12 (qtorb/rosmarops-vigil docs/research/2026-12-14-gtm-294-textos.md §5, §10 and §11), deployed the day 0.24.0 is published. (1) The program's privacy policy (EN page 1175 /privacy/app/, ES page 1162 /es/privacidad/app/, CA the page at privadesa/app): five exact sentences change (the date, the version it applies from, «In short», the heading of what it sends and its usage statistics item); the page is only written if all five are found once, so a policy someone edited is left alone. (2) The 14 posts that carry the dated line of 18-11 (GTM-181) get the new dated line in its place; the three November news posts get it at the start. (3) A few sentences that said nothing leaves your computer change in the posts listed in the plan; each is only replaced if it is found exactly once. (4) The descriptions of three launch posts (excerpt and The SEO Framework description, Open Graph and Twitter fields) lose their last sentence, «No networking code, no telemetry.» or «Still no networking code.». Every post is found by ID or slug and checked before it is written; anything that differs is left alone and logged. Content and excerpt are written by ID with $wpdb (no wp_update_post), so post dates stay as they are, except the policies' modified date, which moves to now. Idempotent: a per-site option marks it done, with a lock. The log (ids, slugs, statuses and which change was made) goes to the option rosmarops_gtm294_log and to wp-content/rosmarops-private/gtm294-<lang>.log, which the deploy reads over SFTP; the deploy then removes this file from the server. Versioned in qtorb/rosmarops-web; do not edit on the server.
 */

if (!defined('ABSPATH')) {
	exit;
}

const ROSMAROPS_GTM294_DONE = 'rosmarops_gtm294_done';
const ROSMAROPS_GTM294_LOCK = 'rosmarops_gtm294_lock';
const ROSMAROPS_GTM294_LOG  = 'rosmarops_gtm294_log';
// The dated line of 18-11 carries this class; the new one carries ROSMAROPS_GTM294_MARK, so a post never gets it twice.
const ROSMAROPS_GTM294_OLD_MARK = 'rosmarops-gtm181';
const ROSMAROPS_GTM294_MARK     = 'rosmarops-gtm294';
const ROSMAROPS_GTM294_POLICY   = [
	'en' => 'https://rosmarops.com/privacy/app/',
	'es' => 'https://rosmarops.com/es/privacidad/app/',
	'ca' => 'https://rosmarops.com/ca/privadesa/app/',
];
// Description fields of The SEO Framework that may hold a post's description, besides its excerpt.
const ROSMAROPS_GTM294_META = ['_genesis_description', '_open_graph_description', '_twitter_description'];

/** The plan for one site, by its home URL, or null for any other site. */
function rosmarops_gtm294_plan($home_url) {
	$plans = [
		'https://rosmarops.com' => ['lang' => 'en', 'policy' => 1175,
			// the posts with the dated line of 18-11 (GTM-181)
			'lines' => [990 => 'my-machine-scored-18-of-100', 1176 => 'rosmarops-is-out', 1184 => 'rosmarops-0-3-0',
				1189 => 'rosmarops-0-4-0', 1202 => 'which-keys-can-your-ai-coding-agent-read'],
			'add_line' => ['whats-new-in-rosmarops-november-2026'],
			'edits' => [
				'which-keys-can-your-ai-coding-agent-read' => [[', and sends nothing.', ', and never sends your keys.']],
				'a-git-worktree-is-not-a-sandbox' => [['Without anything leaving your computer.', 'Without your keys leaving your computer.']],
				'the-accept-everything-button' => [['without anything leaving your computer', 'without your keys leaving your computer']],
				'before-cloning-subagents-skills-mcp' => [['and nothing leaves your computer.', 'and your keys never leave your computer.']],
			],
			'descriptions' => [1176 => ['rosmarops-is-out', ' No networking code, no telemetry.'],
				1184 => ['rosmarops-0-3-0', ' Still no networking code.'], 1189 => ['rosmarops-0-4-0', ' Still no networking code.']]],
		'https://rosmarops.com/es' => ['lang' => 'es', 'policy' => 1162,
			'lines' => [1144 => 'mi-maquina-saco-un-18-de-100', 1163 => 'rosmarops-ya-se-puede-descargar',
				1172 => 'rosmarops-0-3-0', 1177 => 'rosmarops-0-4-0', 1191 => 'que-claves-puede-leer-tu-agente-de-ia'],
			'add_line' => ['novedades-de-rosmarops-noviembre-2026'],
			'edits' => [
				'que-claves-puede-leer-tu-agente-de-ia' => [[', y no envía nada.', ', y nunca envía tus claves.']],
				'una-worktree-de-git-no-es-un-sandbox' => [['Sin que nada salga de tu ordenador.', 'Sin que tus claves salgan de tu ordenador.']],
				'el-boton-de-aceptarlo-todo' => [['sin que nada salga de tu ordenador', 'sin que tus claves salgan de tu ordenador']],
				'servidores-mcp-de-markdown-que-buscaban-credenciales-en-la-nube' => [['y nada sale de tu equipo sin que tú lo apruebes', 'y tus claves nunca salen de tu equipo']],
				'antes-de-clonar-subagentes-skills-mcp' => [['y nada sale de tu ordenador.', 'y tus claves nunca salen de tu ordenador.']],
			],
			'descriptions' => [1163 => ['rosmarops-ya-se-puede-descargar', ' Sin código de red y sin telemetría.'],
				1172 => ['rosmarops-0-3-0', ' Sigue sin código de red.'], 1177 => ['rosmarops-0-4-0', ' Sigue sin código de red.']]],
		'https://rosmarops.com/ca' => ['lang' => 'ca', 'policy' => 'privadesa/app',
			'lines' => [20 => 'la-meva-maquina-va-treure-un-18-de-100', 24 => 'rosmarops-ja-es-pot-descarregar',
				37 => 'rosmarops-0-4-0', 47 => 'quines-claus-pot-llegir-el-teu-agent-dia'],
			'add_line' => ['novetats-de-rosmarops-novembre-2026'],
			'edits' => [
				'quines-claus-pot-llegir-el-teu-agent-dia' => [[', i no envia res.', ', i mai no envia les teves claus.']],
				'una-worktree-de-git-no-es-un-sandbox' => [['Sense que res surti del teu ordinador.', 'Sense que les teves claus surtin del teu ordinador.']],
				'el-boto-dacceptar-ho-tot' => [['sense que res surti del teu ordinador', 'sense que les teves claus surtin del teu ordinador']],
				'abans-de-clonar-subagents-skills-mcp' => [['i res no surt del teu ordinador.', 'i les teves claus mai no surten del teu ordinador.']],
			],
			'descriptions' => [24 => ['rosmarops-ja-es-pot-descarregar', ' Sense codi de xarxa ni telemetria.'],
				37 => ['rosmarops-0-4-0', ' Continua sense codi de xarxa.']]],
	];
	return $plans[rtrim((string) $home_url, '/')] ?? null;
}

/** The new dated line for the start of a post, as a paragraph block. */
function rosmarops_gtm294_line($lang) {
	$lines = [
		'en' => 'Update, 16-12-2026: from version 0.24.0, RosmarOps sends usage statistics by default, after telling you once what they carry; turn them off with <code>rosmarops usage off</code>. Your results and the problem list still leave only with your permission, and your keys never do. What exactly it sends: <a href="%s">the program\'s privacy policy</a>.',
		'es' => 'Actualización del 16-12-2026: desde la versión 0.24.0, RosmarOps envía estadísticas de uso de serie, después de avisarte una vez de lo que llevan; se apagan con <code>rosmarops usage off</code>. Tus resultados y la lista de problemas siguen saliendo solo con tu permiso, y tus claves nunca. Qué envía exactamente: <a href="%s">política de privacidad del programa</a>.',
		'ca' => 'Actualització del 16-12-2026: des de la versió 0.24.0, RosmarOps envia estadístiques d\'ús de sèrie, després d\'avisar-te un cop del que porten; s\'apaguen amb <code>rosmarops usage off</code>. Els teus resultats i la llista de problemes continuen sortint només amb el teu permís, i les teves claus mai. Què envia exactament: <a href="%s">política de privadesa del programa</a>.',
	];
	return '<!-- wp:paragraph {"className":"' . ROSMAROPS_GTM294_MARK . '"} -->' . "\n"
		. '<p class="' . ROSMAROPS_GTM294_MARK . '"><em>' . sprintf($lines[$lang], ROSMAROPS_GTM294_POLICY[$lang]) . '</em></p>' . "\n"
		. "<!-- /wp:paragraph -->";
}

/** The five changes to the program's privacy policy, as written by GTM-181: [old, new]. */
function rosmarops_gtm294_policy_changes($lang) {
	$c = [
		'en' => [
			['Last updated: 18 November 2026.', 'Last updated: 16 December 2026.'],
			['Applies from version 0.15.0, on Windows, macOS and Linux.', 'Applies from version 0.24.0, on Windows, macOS and Linux.'],
			['Nothing it reads on your computer leaves without your permission, and your keys never do.',
				'Your keys and the content of your files never leave your computer. By default it sends usage statistics, which you can turn off; anything else, only with your permission.'],
			['>What it sends, and only with your permission<', '>What it sends, and when<'],
			['Usage statistics: it asks you once. If you say yes, after each review it sends a summary: version, system, how you installed it, which agents it finds, the score, the class, the finding codes, whether your space and the Claude Code plugin are connected, the day and a random install id. The last one sent is in data/rosmarops-usage-last.json. Turn it off with rosmarops usage off. We keep it 400 days, not linked to any account.',
				'Usage statistics, on unless you turn them off. Before the first send it shows you what they carry and how to turn them off; nothing is sent before that. After each review it sends a summary: version, system, how you installed it, which agents it finds, the score, the class, the finding codes, whether your space and the Claude Code plugin are connected, the day and a random install id. The last one sent is in data/rosmarops-usage-last.json. Turn it off with rosmarops usage off. If you said no before version 0.24.0, they stay off. We keep it 400 days, not linked to any account.'],
		],
		'es' => [
			['Última actualización: 18 de noviembre de 2026.', 'Última actualización: 16 de diciembre de 2026.'],
			['Vale desde la versión 0.15.0, en Windows, macOS y Linux.', 'Vale desde la versión 0.24.0, en Windows, macOS y Linux.'],
			['Lo que lee de tu ordenador no sale sin tu permiso, y tus claves nunca.',
				'Tus claves y el contenido de tus ficheros nunca salen de tu ordenador. De serie envía estadísticas de uso, que puedes apagar; lo demás, solo con tu permiso.'],
			['>Qué envía, y solo con tu permiso<', '>Qué envía, y cuándo<'],
			['Estadísticas de uso: te lo pregunta una vez. Si dices que sí, después de cada revisión envía un resumen: versión, sistema, cómo lo instalaste, qué agentes encuentra, la nota, la clase, los códigos de aviso, si tu espacio y el plugin de Claude Code están conectados, el día y un identificador aleatorio de instalación. Lo último enviado está en data/rosmarops-usage-last.json. Se apaga con rosmarops usage off. Lo guardamos 400 días, sin relación con ninguna cuenta.',
				'Estadísticas de uso, encendidas salvo que las apagues. Antes del primer envío te enseña lo que llevan y cómo apagarlas; antes no se envía nada. Después de cada revisión envía un resumen: versión, sistema, cómo lo instalaste, qué agentes encuentra, la nota, la clase, los códigos de aviso, si tu espacio y el plugin de Claude Code están conectados, el día y un identificador aleatorio de instalación. Lo último enviado está en data/rosmarops-usage-last.json. Se apaga con rosmarops usage off. Si dijiste que no antes de la versión 0.24.0, siguen apagadas. Lo guardamos 400 días, sin relación con ninguna cuenta.'],
		],
		'ca' => [
			['Darrera actualització: 18 de novembre de 2026.', 'Darrera actualització: 16 de desembre de 2026.'],
			['Val des de la versió 0.15.0, a Windows, macOS i Linux.', 'Val des de la versió 0.24.0, a Windows, macOS i Linux.'],
			['El que llegeix del teu ordinador no surt sense el teu permís, i les teves claus mai.',
				'Les teves claus i el contingut dels teus fitxers mai no surten del teu ordinador. De sèrie envia estadístiques d\'ús, que pots apagar; la resta, només amb el teu permís.'],
			['>Què envia, i només amb el teu permís<', '>Què envia, i quan<'],
			['Estadístiques d\'ús: t\'ho pregunta un cop. Si dius que sí, després de cada revisió envia un resum: versió, sistema, com el vas instal·lar, quins agents troba, la nota, la classe, els codis d\'avís, si el teu espai i el plugin de Claude Code estan connectats, el dia i un identificador aleatori d\'instal·lació. L\'últim enviat és a data/rosmarops-usage-last.json. S\'apaga amb rosmarops usage off. El guardem 400 dies, sense relació amb cap compte.',
				'Estadístiques d\'ús, enceses tret que les apaguis. Abans del primer enviament t\'ensenya el que porten i com apagar-les; abans no s\'envia res. Després de cada revisió envia un resum: versió, sistema, com el vas instal·lar, quins agents troba, la nota, la classe, els codis d\'avís, si el teu espai i el plugin de Claude Code estan connectats, el dia i un identificador aleatori d\'instal·lació. L\'últim enviat és a data/rosmarops-usage-last.json. S\'apaga amb rosmarops usage off. Si vas dir que no abans de la versió 0.24.0, continuen apagades. El guardem 400 dies, sense relació amb cap compte.'],
		],
	];
	return $c[$lang];
}

/** The post with this ID, if it has this type, slug and status; otherwise a reason to leave it alone. */
function rosmarops_gtm294_check($id, $type, $slug, $statuses) {
	$p = get_post($id);
	if (!$p) {
		return [null, "{$type} {$id} not found"];
	}
	if ($p->post_type !== $type || $p->post_name !== $slug || !in_array($p->post_status, (array) $statuses, true)) {
		return [null, "{$type} {$id} is {$p->post_type} {$p->post_name} ({$p->post_status}), expected {$type} {$slug}"];
	}
	return [$p, null];
}

/** The only published or scheduled post at a slug, or a reason to leave it alone. */
function rosmarops_gtm294_by_slug($slug) {
	$found = get_posts(['name' => $slug, 'post_type' => 'post', 'post_status' => ['publish', 'future'], 'numberposts' => 2]);
	if (!$found) {
		return [null, "no published post at {$slug}"];
	}
	if (count($found) > 1) {
		return [null, "more than one post at {$slug}"];
	}
	return [$found[0], null];
}

/** Writes a post's content by ID; true when written. */
function rosmarops_gtm294_write($id, $row) {
	global $wpdb;
	if ($wpdb->update($wpdb->posts, $row, ['ID' => $id]) !== 1) {
		return false;
	}
	clean_post_cache($id);
	return true;
}

/** The program's privacy policy: the five sentences, only if each is there once. */
function rosmarops_gtm294_policy($plan, &$log) {
	$lang = $plan['lang'];
	if (is_int($plan['policy'])) {
		[$p, $why] = rosmarops_gtm294_check($plan['policy'], 'page', 'app', 'publish');
	} else {
		$p   = get_page_by_path($plan['policy'], OBJECT, 'page');
		$why = $p ? null : "no page at {$plan['policy']}";
		if ($p && $p->post_status !== 'publish') {
			[$p, $why] = [null, "page {$p->ID} at {$plan['policy']} is {$p->post_status}"];
		}
	}
	if ($p === null) {
		$log[] = "skipped: policy, {$why}";
		return;
	}
	$html = $p->post_content;
	foreach (rosmarops_gtm294_policy_changes($lang) as $i => [$old, $new]) {
		$n = substr_count($html, $old);
		if ($n !== 1) {
			$log[] = "skipped: policy page {$p->ID}, sentence " . ($i + 1) . " found {$n} times; nothing written";
			return;
		}
		$html = str_replace($old, $new, $html);
	}
	$now = current_time('mysql');
	if (!rosmarops_gtm294_write($p->ID, ['post_content' => $html, 'post_modified' => $now, 'post_modified_gmt' => get_gmt_from_date($now)])) {
		$log[] = "failed: policy page {$p->ID} could not be written";
		return;
	}
	$log[] = "done: policy page {$p->ID} says usage statistics are on by default from 0.24.0";
}

/** Runs once on this site. Returns the log lines (also stored), or null when there is nothing to run here. */
function rosmarops_gtm294_run() {
	$plan = rosmarops_gtm294_plan(home_url());
	if ($plan === null || get_option(ROSMAROPS_GTM294_DONE)) {
		return null;
	}
	if (!add_option(ROSMAROPS_GTM294_LOCK, time(), '', false)) {
		if (time() - (int) get_option(ROSMAROPS_GTM294_LOCK) < 600) {
			return null; // another request is running it
		}
		update_option(ROSMAROPS_GTM294_LOCK, time(), false); // a run that died more than ten minutes ago: take over
	}
	$lang = $plan['lang'];
	$line = rosmarops_gtm294_line($lang);
	$log  = ['GTM-294 usage statistics on by default, site ' . $lang . ', ' . gmdate('Y-m-d H:i:s') . ' UTC'];

	rosmarops_gtm294_policy($plan, $log);

	// (2) the dated line of 18-11 gives way to the new one
	$old_line = '/<!-- wp:paragraph \{"className":"' . ROSMAROPS_GTM294_OLD_MARK . '"\} -->\n<p class="' . ROSMAROPS_GTM294_OLD_MARK . '"><em>.*?<\/em><\/p>\n<!-- \/wp:paragraph -->/s';
	foreach ($plan['lines'] as $id => $slug) {
		[$p, $why] = rosmarops_gtm294_check($id, 'post', $slug, 'publish');
		if ($p === null) {
			$log[] = "skipped: line, {$why}";
			continue;
		}
		if (strpos($p->post_content, ROSMAROPS_GTM294_MARK) !== false) {
			$log[] = "skipped: post {$id} {$slug} already has the new line";
			continue;
		}
		$n = preg_match_all($old_line, $p->post_content);
		if ($n !== 1) {
			$log[] = "skipped: post {$id} {$slug} has the line of 18-11 {$n} times; nothing written";
			continue;
		}
		$html = preg_replace_callback($old_line, function () use ($line) { return $line; }, $p->post_content, 1);
		$log[] = rosmarops_gtm294_write($id, ['post_content' => $html])
			? "done: post {$id} {$slug} has the new dated line in place of the one of 18-11"
			: "failed: post {$id} {$slug} could not be written";
	}
	foreach ($plan['add_line'] as $slug) {
		[$p, $why] = rosmarops_gtm294_by_slug($slug);
		if ($p === null) {
			$log[] = "skipped: line, {$why}";
		} elseif (strpos($p->post_content, ROSMAROPS_GTM294_MARK) !== false) {
			$log[] = "skipped: post {$p->ID} {$slug} already has the new line";
		} else {
			$log[] = rosmarops_gtm294_write($p->ID, ['post_content' => $line . "\n\n" . $p->post_content])
				? "done: post {$p->ID} {$slug} has the new dated line at the start"
				: "failed: post {$p->ID} {$slug} could not be written";
		}
	}

	// (3) sentences that said nothing leaves your computer
	foreach ($plan['edits'] as $slug => $pairs) {
		[$p, $why] = rosmarops_gtm294_by_slug($slug);
		if ($p === null) {
			$log[] = "skipped: sentence, {$why}";
			continue;
		}
		$p    = get_post($p->ID); // after a dated line, the content as it is now
		$html = $p->post_content;
		foreach ($pairs as $i => [$old, $new]) {
			$n = substr_count($html, $old);
			if ($n !== 1) {
				$log[] = "skipped: post {$p->ID} {$slug}, sentence " . ($i + 1) . " found {$n} times";
				continue;
			}
			$html = str_replace($old, $new, $html);
		}
		if ($html === $p->post_content) {
			continue;
		}
		$log[] = rosmarops_gtm294_write($p->ID, ['post_content' => $html])
			? "done: post {$p->ID} {$slug}, sentence changed"
			: "failed: post {$p->ID} {$slug} could not be written";
	}

	// (4) the descriptions of the launch posts lose their last sentence
	foreach ($plan['descriptions'] as $id => [$slug, $tail]) {
		[$p, $why] = rosmarops_gtm294_check($id, 'post', $slug, 'publish');
		if ($p === null) {
			$log[] = "skipped: description, {$why}";
			continue;
		}
		$p       = get_post($id);
		$changed = [];
		if (strpos((string) $p->post_excerpt, $tail) !== false) {
			if (rosmarops_gtm294_write($id, ['post_excerpt' => str_replace($tail, '', $p->post_excerpt)])) {
				$changed[] = 'excerpt';
			} else {
				$log[] = "failed: post {$id} {$slug}, excerpt could not be written";
			}
		}
		foreach (ROSMAROPS_GTM294_META as $key) {
			$v = (string) get_post_meta($id, $key, true);
			if (strpos($v, $tail) !== false) {
				update_post_meta($id, $key, str_replace($tail, '', $v));
				$changed[] = $key;
			}
		}
		$log[] = $changed
			? "done: post {$id} {$slug}, description shortened in " . implode(', ', $changed)
			: "skipped: post {$id} {$slug}, no description holds its last sentence";
	}

	update_option(ROSMAROPS_GTM294_LOG, $log, false);
	update_option(ROSMAROPS_GTM294_DONE, gmdate('c'), false);
	delete_option(ROSMAROPS_GTM294_LOCK);
	$dir = WP_CONTENT_DIR . '/rosmarops-private';
	if (!is_dir($dir) && !@mkdir($dir, 0750)) {
		error_log('rosmarops-gtm294: cannot create ' . $dir);
		return $log;
	}
	if (!file_exists($dir . '/.htaccess')) {
		@file_put_contents($dir . '/.htaccess', "Require all denied\n");
	}
	@file_put_contents($dir . '/gtm294-' . $lang . '.log', implode("\n", $log) . "\n", FILE_APPEND);
	return $log;
}

add_action('wp_loaded', function () {
	if (wp_doing_ajax() || wp_doing_cron()) {
		return;
	}
	rosmarops_gtm294_run();
});
