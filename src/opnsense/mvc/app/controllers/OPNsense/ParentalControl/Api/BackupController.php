<?php

namespace OPNsense\ParentalControl\Api;

use OPNsense\Base\ApiControllerBase;
use OPNsense\Core\Backend;

class BackupController extends ApiControllerBase
{
    /**
     * Create a backup archive with all plugin data and offer it for download.
     */
    public function downloadAction()
    {
        $response = trim((new Backend())->configdRun('parentalcontrol backupcreate'));
        if (!preg_match('#^/tmp/parentalcontrol-backup-[0-9]{8}-[0-9]{6}\.tar\.gz$#', $response) ||
            !is_file($response)) {
            return ['status' => 'failed', 'message' => gettext('The backup could not be created.')];
        }
        $this->response->setContentType('application/octet-stream');
        $this->response->setRawHeader('Content-Disposition: attachment; filename=' . basename($response));
        $this->response->setRawHeader('Content-length: ' . filesize($response));
        $this->response->setRawHeader('Pragma: no-cache');
        $this->response->setRawHeader('Expires: 0');
        $this->response->setContent(fopen($response, 'r'), true);
    }

    /**
     * Restore plugin configuration and state from an uploaded backup archive.
     */
    public function restoreAction()
    {
        $this->throwReadOnly();
        if (!$this->request->isPost()) {
            return ['status' => 'failed'];
        }
        if (empty($_FILES['backupfile']) || $_FILES['backupfile']['error'] != UPLOAD_ERR_OK ||
            !is_uploaded_file($_FILES['backupfile']['tmp_name'])) {
            return ['status' => 'failed', 'message' => gettext('The file could not be uploaded.')];
        }
        $target = '/tmp/parentalcontrol-restore-' . bin2hex(random_bytes(8)) . '.tar.gz';
        if (!move_uploaded_file($_FILES['backupfile']['tmp_name'], $target)) {
            return ['status' => 'failed', 'message' => gettext('The file could not be uploaded.')];
        }
        $result = json_decode(trim((new Backend())->configdRun('parentalcontrol backuprestore ' . $target)), true);
        @unlink($target);
        if (!is_array($result) || !isset($result['status'])) {
            return ['status' => 'failed', 'message' => gettext('The backup could not be restored.')];
        }
        return $result;
    }
}