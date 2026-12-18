import { Request, Response } from 'express';
import { tagService } from '../services/tag.service';

export const tagController = {
  async getAll(_req: Request, res: Response) {
    try {
      await tagService.ensureDefaultTags();
      const tags = await tagService.getAll();
      res.json({ data: tags });
    } catch (error) {
      console.error('getTags error:', error);
      res.status(500).json({ error: 'Failed to get tags' });
    }
  },
};
