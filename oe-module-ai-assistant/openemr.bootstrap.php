<?php

/**
 * AI Assistant Module Bootstrap
 *
 * @package   OpenEMR
 * @link      https://www.open-emr.org
 * @license   https://github.com/openemr/openemr/blob/master/LICENSE GNU General Public License 3
 */

use OpenEMR\Modules\AiAssistant\Bootstrap;

// $classLoader and $eventDispatcher are provided by OpenEMR's ModulesApplication::loadCustomModule()
$classLoader->registerNamespaceIfNotExists(
    'OpenEMR\\Modules\\AiAssistant\\',
    __DIR__ . DIRECTORY_SEPARATOR . 'src'
);

$bootstrap = new Bootstrap($eventDispatcher);
$bootstrap->subscribeToEvents();
