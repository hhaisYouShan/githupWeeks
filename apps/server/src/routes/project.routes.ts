import { Router } from 'express';
import { projectController } from '../controllers/project.controller';

const router = Router();

router.get('/favorites', projectController.getFavorites);
router.get('/:projectId/history', projectController.getHistory);
router.post('/:projectId/favorite', projectController.favorite);
router.delete('/:projectId/favorite', projectController.unfavorite);
router.post('/:projectId/tags', projectController.addTag);
router.delete('/:projectId/tags/:tagId', projectController.removeTag);

export default router;
