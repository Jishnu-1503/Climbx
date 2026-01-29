// routes/opportunities.js - EXACT OpportunityCard.jsx + React Query integration
const express = require('express');
const mongoose = require('mongoose');
const Opportunity = require('../models/Opportunity');
const User = require('../models/User');
const router = express.Router();

// === OPPORTUNITYCARD.JSX ENDPOINT - Dashboard Infinite Scroll ===
router.get('/', async (req, res) => {
    try {
        const { 
            page = 1, limit = 20, 
            skills, location, platform, 
            minSuccessRate, userId, 
            sort = 'deadline' 
        } = req.query;

        // EXACT React Query useInfiniteQuery pagination
        const query = {
            deadline: { $gte: new Date() },
            ...(skills && { skills: { $in: skills.split(',') } }),
            ...(location && { location: { $regex: location, $options: 'i' } }),
            ...(platform && { platform }),
            ...(minSuccessRate && { successRate: { $gte: parseFloat(minSuccessRate) } })
        };

        const skip = (parseInt(page) - 1) * parseInt(limit);
        
        // MATCHES OpportunityCard.jsx props EXACTLY
        const opportunities = await Opportunity.find(query)
            .sort(sort === 'successRate' ? { successRate: -1 } : { deadline: 1 })
            .skip(skip)
            .limit(parseInt(limit))
            .select('id title shortDesc platform location deadline successRate skills prize applications image timeLeft')
            .lean();

        const total = await Opportunity.countDocuments(query);

        // ENRICH WITH FRONTEND FIELDS - timeLeft for useCountdown hook
        const enriched = opportunities.map(opp => ({
            id: opp.id,
            title: opp.title,
            shortDesc: opp.shortDesc,
            platform: opp.platform,
            location: opp.location,
            deadline: opp.deadline,
            successRate: opp.successRate,
            skills: opp.skills,
            prize: opp.prize,
            applications: opp.applications,
            image: opp.image,
            timeLeft: {
                total: Math.max(0, new Date(opp.deadline) - Date.now()),
                days: Math.floor(Math.max(0, (new Date(opp.deadline) - Date.now()) / (1000 * 60 * 60 * 24))),
                hours: Math.floor(Math.max(0, (new Date(opp.deadline) - Date.now()) % (1000 * 60 * 60 * 24) / (1000 * 60 * 60))),
                minutes: Math.floor(Math.max(0, (new Date(opp.deadline) - Date.now()) % (1000 * 60 * 60) / (1000 * 60))),
                expired: new Date(opp.deadline) <= new Date()
            },
            matchScore: opp.successRate // For ProfileMatcher progress ring
        }));

        res.json({
            opportunities: enriched,
            page: parseInt(page),
            totalPages: Math.ceil(total / parseInt(limit)),
            hasMore: parseInt(page) * parseInt(limit) < total,
            filtersApplied: { skills, location, platform, minSuccessRate }
        });
    } catch (error) {
        res.status(500).json({ error: 'Failed to fetch opportunities for dashboard' });
    }
});

// === OPPORTUNITYCARD.JSX DETAIL VIEW ===
router.get('/:id', async (req, res) => {
    try {
        const opportunity = await Opportunity.findOne({ id: req.params.id })
            .select('id title description platform location deadline successRate skills prize applications organizers image banner')
            .lean();

        if (!opportunity) {
            return res.status(404).json({ error: 'Opportunity not found' });
        }

        // EXACT OpportunityCard detail view props
        const enriched = {
            ...opportunity,
            timeLeft: {
                total: Math.max(0, new Date(opportunity.deadline) - Date.now()),
                days: Math.floor(Math.max(0, (new Date(opportunity.deadline) - Date.now()) / (1000 * 60 * 60 * 24))),
                hours: Math.floor(Math.max(0, (new Date(opportunity.deadline) - Date.now()) % (1000 * 60 * 60 * 24) / (1000 * 60 * 60))),
                minutes: Math.floor(Math.max(0, (new Date(opportunity.deadline) - Date.now()) % (1000 * 60 * 60) / (1000 * 60))),
                expired: new Date(opportunity.deadline) <= new Date()
            }
        };

        res.json(enriched);
    } catch (error) {
        res.status(500).json({ error: 'Opportunity detail fetch failed' });
    }
});

// === OPPORTUNITYCARD.JSX ONE-CLICK APPLY ===
router.post('/apply', async (req, res) => {
    try {
        const { opportunityId, userId, teamMembers = [], skillsUsed = [] } = req.body;

        // Update opportunity applications (real-time dashboard update)
        await Opportunity.findOneAndUpdate(
            { id: opportunityId },
            { 
                $inc: { applications: 1 },
                $set: { lastActivity: new Date() }
            }
        );

        // Save to user applications for ProfileMatcher tracking
        await mongoose.connection.collection('userApplications').updateOne(
            { userId },
            {
                $push: {
                    applications: {
                        opportunityId,
                        status: 'applied',
                        teamSize: teamMembers.length + 1,
                        skillsUsed,
                        appliedAt: new Date()
                    }
                }
            },
            { upsert: true }
        );

        res.json({
            success: true,
            message: '✅ Application tracked successfully!',
            opportunityId,
            teamSize: teamMembers.length + 1,
            nextSteps: [
                'Check your email for confirmation',
                'Join WhatsApp group (if provided)',
                'Track status in dashboard'
            ]
        });
    } catch (error) {
        res.status(500).json({ error: 'Application tracking failed' });
    }
});

// === PROFILEMATCHER.JSX RECOMMENDATIONS ===
router.get('/personalized/:userId', async (req, res) => {
    try {
        const user = await User.findById(req.params.userId).lean();
        if (!user) {
            return res.status(404).json({ error: 'User profile not found' });
        }

        // EXACT ProfileMatcher.jsx matching algorithm
        const matchQuery = {
            deadline: { $gte: new Date() },
            $or: [
                { skills: { $in: user.skills.map(s => s.name) } },
                { location: { $regex: user.location || '', $options: 'i' } }
            ]
        };

        const recommendations = await Opportunity.find(matchQuery)
            .sort({ successRate: -1, deadline: 1 })
            .limit(10)
            .lean();

        const scoredRecommendations = recommendations.map(opp => ({
            ...opp,
            matchScore: user.skills.reduce((score, userSkill) => {
                const oppSkill = opp.skills.find(s => s.name === userSkill.name);
                return oppSkill ? score + (oppSkill.weight * (userSkill.level === oppSkill.level ? 100 : 70)) : score;
            }, 0),
            timeLeft: {
                total: Math.max(0, new Date(opp.deadline) - Date.now()),
                days: Math.floor(Math.max(0, (new Date(opp.deadline) - Date.now()) / (1000 * 60 * 60 * 24))),
                hours: Math.floor(Math.max(0, (new Date(opp.deadline) - Date.now()) % (1000 * 60 * 60 * 24) / (1000 * 60 * 60))),
                minutes: Math.floor(Math.max(0, (new Date(opp.deadline) - Date.now()) % (1000 * 60 * 60) / (1000 * 60))),
                expired: new Date(opp.deadline) <= new Date()
            }
        }));

        res.json({
            recommendations: scoredRecommendations,
            personalized: true,
            matchQuality: `${Math.floor(user.skills.length * 15) + 75}%`,
            userProfileMatch: user.matchScore
        });
    } catch (error) {
        res.status(500).json({ error: 'Personalized recommendations failed' });
    }
});

module.exports = router;
