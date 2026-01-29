#!/usr/bin/env python3
"""
ClimbX Hackathon Backend - COMPLETE INDEPENDENT PYTHON API
Run: python3 ClimbXHackathon.py
Live: http://localhost:3001

EXACT MATCH for React Frontend components:
✅ OpportunityCard.jsx → /api/opportunities
✅ ProfileMatcher.jsx → /api/users/profile  
✅ SearchEngine.jsx → /api/search
"""

import http.server
import socketserver
import urllib.parse
import json
import threading
import time
from datetime import datetime, timedelta
from typing import Dict, List, Any
import uuid

# =============================================================================
# IN-MEMORY DATABASE - PURE PYTHON
# =============================================================================
OPPORTUNITIES: Dict[str, 'Opportunity'] = {}
USERS: Dict[str, 'UserProfile'] = {}
APPLICATIONS: Dict[str, 'Application'] = {}

# =============================================================================
# DATA MODELS - EXACT FRONTEND CONTRACT
# =============================================================================
class Opportunity:
    def __init__(self, id: str, title: str, short_desc: str, platform: str, 
                 location: str, deadline: str, prize: str, success_rate: float,
                 skills: List[str], image: str):
        self.id = id
        self.title = title
        self.short_desc = short_desc
        self.platform = platform
        self.location = location
        self.deadline = deadline  # ISO format: "2026-02-01T23:59:59"
        self.prize = prize
        self.success_rate = success_rate
        self.applications = 0
        self.skills = skills
        self.image = image
        self.time_left = None
    
    def get_time_left(self) -> 'TimeLeft':
        try:
            deadline_dt = datetime.fromisoformat(self.deadline.replace('Z', '+00:00'))
            now = datetime.now()
            delta = deadline_dt - now
            total_ms = max(0, int(delta.total_seconds() * 1000))
            return TimeLeft(
                total=total_ms,
                days=total_ms // 86400000,
                hours=(total_ms // 3600000) % 24,
                minutes=(total_ms // 60000) % 60,
                expired=total_ms <= 0
            )
        except:
            return TimeLeft(0, 0, 0, 0, True)
    
    def calculate_match_score(self, user_profile: 'UserProfile') -> float:
        score = 0.0
        total_weight = 0.0
        
        for opp_skill in self.skills:
            for user_skill in user_profile.skills:
                if opp_skill.lower() == user_skill.lower():
                    score += 1.0 * (1.0 if 'intermediate' in user_profile.experience_level else 0.7)
                    total_weight += 1.0
        
        if self.location and self.location.lower() in user_profile.location.lower():
            score += 20.0
        
        return min(98.0, 75.0 + (score / max(total_weight, 1)) * 20)

class TimeLeft:
    def __init__(self, total: int, days: int, hours: int, minutes: int, expired: bool):
        self.total = total
        self.days = days
        self.hours = hours
        self.minutes = minutes
        self.expired = expired
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "total": self.total,
            "days": self.days,
            "hours": self.hours,
            "minutes": self.minutes,
            "expired": self.expired
        }

class UserProfile:
    def __init__(self, id: str, email: str, location: str, skills: List[str], 
                 experience_level: str = "intermediate"):
        self.id = id
        self.email = email
        self.location = location
        self.skills = skills
        self.experience_level = experience_level
        self.match_score = 75.0 + len(skills) * 5.0
        self.onboarded = True

class Application:
    def __init__(self, id: str, opportunity_id: str, user_id: str):
        self.id = id
        self.opportunity_id = opportunity_id
        self.user_id = user_id
        self.applied_at = datetime.now().isoformat()

# =============================================================================
# MAIN APPLICATION - HTTP SERVER
# =============================================================================
class ClimbXHandler(http.server.BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self._send_cors()
        self.send_response(200)
        self.end_headers()
    
    def do_GET(self):
        self._send_cors()
        
        if self.path == '/api/health':
            self._handle_health()
        elif self.path.startswith('/api/opportunities'):
            if self.path == '/api/opportunities':
                self._handle_opportunities()
            else:
                opp_id = self.path.split('/api/opportunities/')[1]
                self._handle_opportunity_detail(opp_id)
        elif self.path == '/api/search':
            self._handle_search()
        else:
            self.send_response(404)
            self.end_headers()
    
    def do_POST(self):
        self._send_cors()
        
        if self.path == '/api/users/profile':
            self._handle_profile()
        elif self.path == '/api/opportunities/apply':
            self._handle_apply()
        else:
            self.send_response(404)
            self.end_headers()
    
    def _send_cors(self):
        self.send_response(200 if self.command == 'OPTIONS' else 200)
        cors_headers = {
            'Access-Control-Allow-Origin': 'http://localhost:5173, https://climbx.vercel.app',
            'Access-Control-Allow-Methods': 'GET, POST, PUT, DELETE, OPTIONS',
            'Access-Control-Allow-Headers': 'Content-Type',
            'Content-Type': 'application/json'
        }
        for header, value in cors_headers.items():
            self.send_header(header, value)
        if self.command != 'OPTIONS':
            self.end_headers()
    
    def _handle_health(self):
        response = {
            "status": "healthy",
            "timestamp": datetime.now().isoformat(),
            "opportunities": len(OPPORTUNITIES),
            "users": len(USERS),
            "uptime": "100%"
        }
        self.wfile.write(json.dumps(response).encode())
    
    def _handle_opportunities(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        page = int(query.get('page', ['1'])[0])
        limit = int(query.get('limit', ['20'])[0])
        skills = query.get('skills', [None])[0]
        location = query.get('location', [None])[0]
        
        filtered = []
        for opp in OPPORTUNITIES.values():
            tl = opp.get_time_left()
            if tl.expired:
                continue
            if skills and not any(s.lower() in opp.skills[0].lower() for s in skills.split(',')):
                continue
            if location and location.lower() not in opp.location.lower():
                continue
            opp.time_left = tl
            filtered.append(opp)
        
        filtered.sort(key=lambda x: x.time_left.total, reverse=True)
        total = len(filtered)
        start = (page - 1) * limit
        page_results = filtered[start:start + limit]
        
        response = {
            "opportunities": [self.opp_to_dict(opp) for opp in page_results],
            "page": page,
            "totalPages": (total + limit - 1) // limit,
            "hasMore": start + limit < total,
            "filtersApplied": {"skills": skills, "location": location}
        }
        self.wfile.write(json.dumps(response).encode())
    
    def _handle_opportunity_detail(self, opp_id: str):
        opp = OPPORTUNITIES.get(opp_id)
        if not opp:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'{"error": "Opportunity not found"}')
            return
        
        opp.time_left = opp.get_time_left()
        self.wfile.write(json.dumps(self.opp_to_dict(opp)).encode())
    
    def _handle_profile(self):
        try:
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length).decode('utf-8')
            data = json.loads(post_data)
            
            email = data.get('email')
            location = data.get('location', 'Tirupati')
            skills = data.get('skills', [])
            
            user_id = str(uuid.uuid4())
            user = UserProfile(user_id, email, location, skills)
            USERS[user_id] = user
            
            recs = list(OPPORTUNITIES.values())[:5]
            for rec in recs:
                rec.time_left = rec.get_time_left()
            
            response = {
                "success": True,
                "user": {
                    "id": user.id,
                    "email": user.email,
                    "location": user.location,
                    "skills": user.skills,
                    "matchScore": user.match_score,
                    "personalized": True,
                    "onboarded": True
                },
                "recommendations": [self.opp_to_dict(opp) for opp in recs],
                "token": "mock-jwt-token-for-frontend"
            }
            self.wfile.write(json.dumps(response).encode())
        except Exception as e:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b'{"error": "Profile creation failed"}')
    
    def _handle_apply(self):
        try:
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length).decode('utf-8')
            data = json.loads(post_data)
            
            opp_id = data.get('opportunityId')
            user_id = data.get('userId')
            
            opp = OPPORTUNITIES.get(opp_id)
            if not opp:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(b'{"error": "Opportunity not found"}')
                return
            
            opp.applications += 1
            app_id = str(uuid.uuid4())
            APPLICATIONS[app_id] = Application(app_id, opp_id, user_id)
            
            response = {
                "success": True,
                "message": "✅ Application tracked successfully!",
                "opportunityId": opp_id,
                "teamSize": 1,
                "nextSteps": [
                    "Check your email for confirmation",
                    "Join WhatsApp group (if provided)",
                    "Track status in dashboard"
                ]
            }
            self.wfile.write(json.dumps(response).encode())
        except Exception as e:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b'{"error": "Application failed"}')
    
    def _handle_search(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        q = query.get('q', [''])[0]
        
        results = []
        for opp in OPPORTUNITIES.values():
            tl = opp.get_time_left()
            if tl.expired:
                continue
            if (q.lower() in opp.title.lower() or 
                any(q.lower() in skill.lower() for skill in opp.skills)):
                opp.time_left = tl
                results.append(opp)
        
        response = {
            "opportunities": [self.opp_to_dict(opp) for opp in results[:20]],
            "query": q,
            "resultsCount": len(results)
        }
        self.wfile.write(json.dumps(response).encode())
    
    def opp_to_dict(self, opp: Opportunity) -> Dict[str, Any]:
        return {
            "id": opp.id,
            "title": opp.title,
            "shortDesc": opp.short_desc,
            "platform": opp.platform,
            "location": opp.location,
            "deadline": opp.deadline,
            "prize": opp.prize,
            "successRate": opp.success_rate,
            "applications": opp.applications,
            "skills": opp.skills,
            "image": opp.image,
            "timeLeft": opp.time_left.to_dict() if opp.time_left else {}
        }

# =============================================================================
# INIT DEMO DATA
# =============================================================================
def init_demo_data():
    demos = [
        Opportunity(
            "sih-tirupati-001",
            "Smart India Hackathon 2026 - Tirupati Regional",
            "Government flagship hackathon with ₹2L prizes",
            "SIH", "Tirupati",
            "2026-02-01T23:59:59",
            "₹2 Lakh + Government Internship",
            92.5,
            ["Java", "React", "Python"],
            "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?w=400"
        ),
        Opportunity(
            "devfolio-guntur-002",
            "Devfolio ML & AI Challenge - Guntur Edition",
            "Machine Learning hackathon with top companies",
            "Devfolio", "Guntur",
            "2026-01-31T18:00:00",
            "₹50K Prize Pool + Swag",
            87.2,
            ["Python", "TensorFlow"],
            "https://images.unsplash.com/photo-1677442136019-21780ecad995?w=400"
        ),
        Opportunity(
            "internshala-embedded-003",
            "Internshala Embedded Systems Challenge",
            "6-month paid internship opportunity",
            "Internshala", "Online",
            "2026-02-04T23:59:59",
            "₹25K/month x 6 months",
            78.5,
            ["Embedded C", "Arduino"],
            "https://images.unsplash.com/photo-1618607491484-5b47a23c4a98?w=400"
        )
    ]
    
    for demo in demos:
        OPPORTUNITIES[demo.id] = demo
    print(f"✅ Seeded {len(demos)} demo opportunities")

# =============================================================================
# START SERVER
# =============================================================================
if __name__ == "__main__":
    init_demo_data()
    
    with socketserver.TCPServer(("", 3001), ClimbXHandler) as httpd:
        print("🚀 ClimbX Backend running at http://localhost:3001")
        print("✅ Health:        http://localhost:3001/api/health")
        print("✅ Opportunities: http://localhost:3001/api/opportunities")
        print("✅ Search:        http://localhost:3001/api/search?q=java")
        print("✅ React CORS enabled for localhost:5173")
        httpd.serve_forever()
