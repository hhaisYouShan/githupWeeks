import { Request, Response } from 'express';
import { projectService } from '../services/project.service';

export const projectController = {
  async getHistory(req: Request, res: Response) {
    try {
      const projectId = req.params.projectId as string;
      const result = await projectService.getHistory(projectId);
      res.json({ data: result });
    } catch (error) {
      console.error('getHistory error:', error);
      res.status(500).json({ error: 'Failed to get project history' });
    }
  },

  async favorite(req: Request, res: Response) {
    try {
      const projectId = req.params.projectId as string;
      const result = await projectService.favorite(projectId);
      res.json({ data: result });
    } catch (error) {
      console.error('favorite error:', error);
      res.status(500).json({ error: 'Failed to favorite project' });
    }
  },

  async unfavorite(req: Request, res: Response) {
    try {
      const projectId = req.params.projectId as string;
      const result = await projectService.unfavorite(projectId);
      res.json({ data: result });
    } catch (error) {
      console.error('unfavorite error:', error);
      res.status(500).json({ error: 'Failed to unfavorite project' });
    }
  },

  async addTag(req: Request, res: Response) {
    try {
      const projectId = req.params.projectId as string;
      const { tagId } = req.body;

      if (!tagId) {
        res.status(400).json({ error: 'tagId is required' });
        return;
      }

      const result = await projectService.addTag(projectId, tagId);
      res.json({ data: result });
    } catch (error) {
      console.error('addTag error:', error);
      res.status(500).json({ error: 'Failed to add tag' });
    }
  },

  async removeTag(req: Request, res: Response) {
    try {
      const projectId = req.params.projectId as string;
      const tagId = req.params.tagId as string;
      const result = await projectService.removeTag(projectId, tagId);
      res.json({ data: result });
    } catch (error) {
      console.error('removeTag error:', error);
      res.status(500).json({ error: 'Failed to remove tag' });
    }
  },

  async getFavorites(req: Request, res: Response) {
    try {
      const tags = req.query.tags
        ? (req.query.tags as string).split(',').filter(Boolean)
        : undefined;
      const directions = req.query.directions
        ? (req.query.directions as string).split(',').filter(Boolean)
        : undefined;
      const keyword = req.query.keyword as string | undefined;

      const result = await projectService.getFavorites({ tags, directions, keyword });
      res.json({ data: result });
    } catch (error) {
      console.error('getFavorites error:', error);
      res.status(500).json({ error: 'Failed to get favorites' });
    }
  },
};
