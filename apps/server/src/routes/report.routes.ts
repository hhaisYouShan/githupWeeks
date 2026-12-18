import { Router } from 'express';
import { reportController } from '../controllers/report.controller';

const router = Router();

router.get('/dates', reportController.getDates);
router.get('/:reportDate/imports', reportController.getImportVersions);
router.post('/:reportDate/imports/:importId/apply', reportController.applyImportVersion);
router.get('/:reportDate/projects', reportController.getProjects);
router.get('/:reportDate', reportController.getByDate);
router.post('/import', reportController.importReport);

export default router;
