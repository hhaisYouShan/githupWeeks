import { Request, Response } from 'express';
import { reportService } from '../services/report.service';

export const reportController = {
  async getDates(_req: Request, res: Response) {
    try {
      const dates = await reportService.getDates();
      res.json({ data: dates });
    } catch (error) {
      console.error('getDates error:', error);
      res.status(500).json({ error: 'Failed to get dates' });
    }
  },

  async getByDate(req: Request, res: Response) {
    try {
      const reportDate = req.params.reportDate as string;
      const report = await reportService.getByDate(reportDate);
      if (!report) {
        res.status(404).json({ error: 'Report not found' });
        return;
      }
      res.json({ data: report });
    } catch (error) {
      console.error('getByDate error:', error);
      res.status(500).json({ error: 'Failed to get report' });
    }
  },

  async getProjects(req: Request, res: Response) {
    try {
      const reportDate = req.params.reportDate as string;
      const tags = req.query.tags
        ? (req.query.tags as string).split(',').filter(Boolean)
        : undefined;
      const directions = req.query.directions
        ? (req.query.directions as string).split(',').filter(Boolean)
        : undefined;
      const keyword = req.query.keyword as string | undefined;

      const projects = await reportService.getProjects(reportDate, {
        tags,
        directions,
        keyword,
      });
      res.json({ data: projects });
    } catch (error) {
      console.error('getProjects error:', error);
      res.status(500).json({ error: 'Failed to get projects' });
    }
  },

  async importReport(req: Request, res: Response) {
    try {
      const body = req.body;

      if (!body.reportDate) {
        res.status(400).json({ error: 'reportDate is required' });
        return;
      }
      if (!Array.isArray(body.projects)) {
        res.status(400).json({ error: 'projects must be an array' });
        return;
      }
      for (const p of body.projects) {
        if (!p.repoFullName || !p.name || !p.githubUrl) {
          res.status(400).json({
            error: 'Each project must have repoFullName, name, and githubUrl',
          });
          return;
        }
      }

      const result = await reportService.importReport(body);
      res.json({ data: result });
    } catch (error) {
      console.error('importReport error:', error);
      res.status(500).json({ error: 'Failed to import report' });
    }
  },

  async getImportVersions(req: Request, res: Response) {
    try {
      const reportDate = req.params.reportDate as string;
      const versions = await reportService.getImportVersions(reportDate);
      if (!versions) {
        res.status(404).json({ error: 'Report not found' });
        return;
      }
      res.json({ data: versions });
    } catch (error) {
      console.error('getImportVersions error:', error);
      res.status(500).json({ error: 'Failed to get import versions' });
    }
  },

  async applyImportVersion(req: Request, res: Response) {
    try {
      const reportDate = req.params.reportDate as string;
      const importId = req.params.importId as string;
      const result = await reportService.applyImportVersion(reportDate, importId);
      res.json({ data: result });
    } catch (error) {
      console.error('applyImportVersion error:', error);
      res.status(500).json({ error: 'Failed to apply import version' });
    }
  },
};
