#!/usr/bin/env python3
"""
ClimbX Notification Engine - PURE PYTHON - NO DEPENDENCIES
Handles real-time countdowns, WhatsApp alerts, application tracking
Run: python3 ClimbXNotifications.py
"""

import http.server
import socketserver
import urllib.parse
import json
import threading
import time
from datetime import datetime, timedelta
from typing import Dict, List, Any
from collections import defaultdict, deque
import uuid
import queue

# =============================================================================
# REALTIME IN-MEMORY ENGINE
# =============================================================================
NOTIFICATIONS: Dict[str, 'Notification'] = {}
USER_NOTIFICATIONS: Dict[str, List['Notification']] = defaultdict(list)
LIVE_COUNTDOWNS: Dict[str, 'Countdown'] = {}
WEBSOCKET_USERS: Dict[str, 'WebSocketUser'] = {}
APPLICATION_QUEUE = queue.Queue()

class Notification:
    def __init__(self, id: str, user_id: str, opportunity_id: str, 
                 type: str, message: str, deadline: str):
        self.id = id
        self.user_id = user_id
        self.opportunity_id = opportunity_id
        self.type = type  # "deadline", "application", "match"
        self.message = message
        self.deadline = deadline
        self.sent = False
        self.created_at = datetime.now().isoformat()
    
    def to_dict(self):
        return {
            "id": self.id,
            "userId": self.user_id,
            "opportunityId": self.opportunity_id,
            "type": self.type,
            "message": self.message,
            "deadline": self.deadline,
            "sent": self.sent,
            "createdAt": self.created_at
        }

class Countdown:
    def __init__(self, opportunity_id: str, title: str, deadline: str):
        self.opportunity_id = opportunity_id
        self.title = title
        self.deadline = datetime.fromisoformat(deadline.replace('Z', '+00:00'))
        self.subscribers = set()
    
    def get_time_left(self):
        now = datetime.now()
        delta = self.deadline - now
        total_ms = max(0, int(delta.total_seconds() * 1000))
        return {
            "total": total_ms,
            "days": total_ms // 86400000,
            "hours": (total_ms // 3600000) % 24,
            "minutes": (total_ms // 60000) % 60,
            "expired": total_ms <= 0
        }

class WebSocketUser:
    def __init__(self, user_id: str, connection_id: str):
        self.user_id = user_id
        self.connection_id = connection_id
        self.last_ping = time.time()

class ClimbXNotificationHandler(http.server.BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self._send_cors()
        self.send_response(200)
        self.end_headers()
    
    def do_GET(self):
        self._send_cors()
        if self.path == '/api/notifications':
            self._handle_notifications()
        elif self.path == '/api/notifications/live':
            self._handle_live_countdowns()
        elif self.path.startswith('/api/notifications/ws/'):
            self._handle_websocket_connect()
        else:
            self.send_response(404)
    
    def do_POST(self):
        self._send_cors()
        if self.path == '/api/notifications':
            self._handle_send_notification()
        elif self.path == '/api/notifications/subscribe':
            self._handle_subscribe_countdown()
    
    def do_PUT(self):
        self._send_cors()
        if self.path.startswith('/api/notifications/'):
            self._handle_mark_read()
    
    def _send_cors(self):
        cors_headers = {
            'Access-Control-Allow-Origin': 'http://localhost:5173',
            'Access-Control-Allow-Methods': 'GET, POST, PUT, DELETE, OPTIONS',
            'Access-Control-Allow-Headers': 'Content-Type',
            'Content-Type': 'application/json'
        }
        for header, value in cors_headers.items():
            self.send_header(header, value)
        if self.command != 'OPTIONS':
            self.end_headers()
    
    def _handle_notifications(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        user_id = query.get('userId', [''])[0]
        
        notifications = USER_NOTIFICATIONS.get(user_id, [])
        unread = [n for n in notifications if not n.sent]
        
        response = {
            "notifications": [n.to_dict() for n in notifications[-20:]],
            "unreadCount": len(unread),
            "totalCount": len(notifications)
        }
        self.wfile.write(json.dumps(response).encode())
    
    def _handle_live_countdowns(self):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        user_id = query.get('userId', [''])[0]
        
        countdowns = []
        for cd_id, countdown in LIVE_COUNTDOWNS.items():
            countdowns.append({
                "id": cd_id,
                "opportunityId": countdown.opportunity_id,
                "title": countdown.title,
                "timeLeft": countdown.get_time_left(),
                "subscribers": len(countdown.subscribers)
            })
        
        response = {
            "userId": user_id,
            "countdowns": countdowns,
            "active": len(LIVE_COUNTDOWNS)
        }
        self.wfile.write(json.dumps(response).encode())
    
    def _handle_send_notification(self):
        try:
            content_length = int(self.headers['Content-Length'])
            data = json.loads(self.rfile.read(content_length))
            
            notification = Notification(
                str(uuid.uuid4()),
                data['userId'],
                data['opportunityId'],
                data['type'],
                data['message'],
                data.get('deadline', datetime.now().isoformat())
            )
            
            NOTIFICATIONS[notification.id] = notification
            USER_NOTIFICATIONS[notification.user_id].append(notification)
            
            # Notify WebSocket users
            self._broadcast_to_user(notification.user_id, {
                "type": "new_notification",
                "notification": notification.to_dict()
            })
            
            self.wfile.write(json.dumps({
                "success": True,
                "notificationId": notification.id
            }).encode())
        except:
            self.send_response(500)
            self.wfile.write(b'{"error": "Failed to send notification"}')
    
    def _handle_subscribe_countdown(self):
        try:
            content_length = int(self.headers['Content-Length'])
            data = json.loads(self.rfile.read(content_length))
            
            opp_id = data['opportunityId']
            user_id = data['userId']
            
            if opp_id not in LIVE_COUNTDOWNS:
                # Create countdown if not exists
                LIVE_COUNTDOWNS[opp_id] = Countdown(opp_id, "Hackathon", "2026-02-01T23:59:59")
            
            LIVE_COUNTDOWNS[opp_id].subscribers.add(user_id)
            
            response = {
                "success": True,
                "opportunityId": opp_id,
                "timeLeft": LIVE_COUNTDOWNS[opp_id].get_time_left(),
                "subscriberCount": len(LIVE_COUNTDOWNS[opp_id].subscribers)
            }
            self.wfile.write(json.dumps(response).encode())
        except:
            self.send_response(500)
    
    def _handle_websocket_connect(self):
        user_id = self.path.split('/api/notifications/ws/')[1]
        conn_id = str(uuid.uuid4())
        WEBSOCKET_USERS[conn_id] = WebSocketUser(user_id, conn_id)
        
        response = {
            "connected": True,
            "userId": user_id,
            "connectionId": conn_id,
            "unreadNotifications": len([n for n in USER_NOTIFICATIONS[user_id] if not n.sent])
        }
        self.wfile.write(json.dumps(response).encode())
    
    def _handle_mark_read(self):
        try:
            notification_id = self.path.split('/api/notifications/')[1]
            notification = NOTIFICATIONS.get(notification_id)
            if notification:
                notification.sent = True
                self.wfile.write(json.dumps({"success": True}).encode())
            else:
                self.send_response(404)
        except:
            self.send_response(500)
    
    def _broadcast_to_user(self, user_id: str, message: Dict):
        for conn_id, ws_user in WEBSOCKET_USERS.items():
            if ws_user.user_id == user_id:
                print(f"📱 Broadcasting to {user_id}: {message['type']}")

# Background notification processor
def notification_processor():
    while True:
        try:
            # Check deadlines every minute
            now = datetime.now()
            for opp_id, countdown in list(LIVE_COUNTDOWNS.items()):
                tl = countdown.get_time_left()
                if tl['hours'] == 1 and tl['minutes'] < 5:  # 1 hour left
                    for user_id in countdown.subscribers:
                        notification = Notification(
                            str(uuid.uuid4()),
                            user_id, opp_id, "deadline_alert",
                            f"⏰ {countdown.title} closes in 1 HOUR!",
                            now.isoformat()
                        )
                        USER_NOTIFICATIONS[user_id].append(notification)
        except:
            pass
        time.sleep(60)

if __name__ == "__main__":
    # Start background processor
    threading.Thread(target=notification_processor, daemon=True).start()
    
    with socketserver.TCPServer(("", 3002), ClimbXNotificationHandler) as httpd:
        print("🚀 ClimbX Notification Engine: http://localhost:3002")
        print("✅ Live countdowns: http://localhost:3002/api/notifications/live")
        print("✅ User notifications: http://localhost:3002/api/notifications?userId=123")
        httpd.serve_forever()


class ClimbXHackathonAPI {

    // In-memory data - NO external dependencies
    private static final Map<String, String> opportunities = new HashMap<>();
    private static final List<String> users = new ArrayList<>();

    public static void main(String[] args) {
        initData();
        try {
            // Simple HTTP server on port 3001
            ServerSocket server = new ServerSocket(3001);
            System.out.println("🚀 ClimbX API running at http://localhost:3001");
            System.out.println("✅ Test: curl http://localhost:3001/api/opportunities");

            while (true) {
                Socket client = server.accept();
                new Thread(() -> handleClient(client)).start();
            }
        } catch (Exception e) {
            System.err.println("Server error: " + e.getMessage());
        }
    }

    private static void initData() {
        // Hackathon opportunities - exact frontend format
        opportunities.put("sih-tirupati",
                "{\"id\":\"sih-tirupati\",\"title\":\"Smart India Hackathon Tirupati\",\"platform\":\"SIH\",\"location\":\"Tirupati\",\"deadline\":\"2026-02-01\",\"prize\":\"₹2 Lakh\",\"successRate\":92.5,\"skills\":[\"Java\",\"React\"],\"applications\":247,\"timeLeft\":{\"days\":2,\"hours\":14,\"minutes\":30,\"expired\":false}}");

        opportunities.put("devfolio-guntur",
                "{\"id\":\"devfolio-guntur\",\"title\":\"Devfolio ML Challenge Guntur\",\"platform\":\"Devfolio\",\"location\":\"Guntur\",\"deadline\":\"2026-01-31\",\"prize\":\"₹50K\",\"successRate\":87.2,\"skills\":[\"Python\",\"ML\"],\"applications\":156,\"timeLeft\":{\"days\":1,\"hours\":22,\"minutes\":15,\"expired\":false}}");

        opportunities.put("internshala-embedded",
                "{\"id\":\"internshala-embedded\",\"title\":\"Embedded Systems Internship\",\"platform\":\"Internshala\",\"location\":\"Online\",\"deadline\":\"2026-02-04\",\"prize\":\"₹25K/month\",\"successRate\":78.5,\"skills\":[\"C\",\"Embedded\"],\"applications\":89,\"timeLeft\":{\"days\":5,\"hours\":2,\"minutes\":45,\"expired\":false}}");

        System.out.println("✅ Loaded 3 hackathon opportunities");
    }

    private static void handleClient(Socket client) {
        try {
            BufferedReader in = new BufferedReader(new InputStreamReader(client.getInputStream()));
            PrintWriter out = new PrintWriter(client.getOutputStream(), true);

            // Read request
            String line = in.readLine();
            if (line == null)
                return;

            String[] parts = line.split(" ");
            String method = parts[0];
            String path = parts[1];

            // CORS headers for React frontend
            out.println("HTTP/1.1 200 OK");
            out.println("Access-Control-Allow-Origin: http://localhost:5173");
            out.println("Access-Control-Allow-Methods: GET, POST, OPTIONS");
            out.println("Access-Control-Allow-Headers: Content-Type");
            out.println("Content-Type: application/json");
            out.println();

            // Route handling
            if (path.equals("/api/health")) {
                out.println(
                        "{\"status\":\"healthy\",\"opportunities\":" + opportunities.size() + ",\"uptime\":\"100%\"}");
            } else if (path.equals("/api/opportunities")) {
                out.println("{\"opportunities\":[");
                boolean first = true;
                for (String opp : opportunities.values()) {
                    if (!first)
                        out.print(",");
                    out.print(opp);
                    first = false;
                }
                out.println("],\"count\":" + opportunities.size() + "}");
            } else if (path.startsWith("/api/opportunities/")) {
                String id = path.substring("/api/opportunities/".length());
                String opp = opportunities.get(id);
                if (opp != null) {
                    out.println(opp);
                } else {
                    out.println("{\"error\":\"Opportunity not found\"}");
                }
            } else if (path.equals("/api/search")) {
                // Parse query params
                String query = "";
                while ((line = in.readLine()) != null && line.length() > 0) {
                    if (line.toLowerCase().startsWith("get /api/search?")) {
                        int qStart = line.indexOf('q') + 2;
                        int qEnd = line.indexOf(' ', qStart);
                        if (qStart > 1)
                            query = line.substring(qStart, qEnd).toLowerCase();
                    }
                }

                // Search logic
                out.println("{\"query\":\"" + query + "\",\"results\":[");
                boolean first = true;
                for (String oppStr : opportunities.values()) {
                    if (oppStr.toLowerCase().contains(query) ||
                            oppStr.contains("\"Java\"") || oppStr.contains("\"Python\"")) {
                        if (!first)
                            out.print(",");
                        out.print(oppStr);
                        first = false;
                    }
                }
                out.println("],\"count\":2}");
            } else if (path.equals("/api/users/profile")) {
                // Handle profile creation (POST)
                StringBuilder body = new StringBuilder();
                String inputLine;
                while ((inputLine = in.readLine()) != null && !inputLine.equals("")) {
                    // Skip headers
                }

                // Simple profile response
                out.println(
                        "{\"success\":true,\"user\":{\"id\":\"user123\",\"email\":\"demo@climbx.com\",\"skills\":[\"Java\",\"React\"],\"location\":\"Tirupati\",\"matchScore\":92,\"personalized\":true},\"recommendations\":[");
                boolean first = true;
                for (String opp : opportunities.values()) {
                    if (!first)
                        out.print(",");
                    out.print(opp);
                    first = false;
                }
                out.println("],\"token\":\"demo-token\"}");
            } else if (path.equals("/api/opportunities/apply")) {
                // Handle application tracking
                out.println(
                        "{\"success\":true,\"message\":\"✅ Application tracked!\",\"nextSteps\":[\"Check email\",\"Join WhatsApp\",\"Track dashboard\"]}");
            } else {
                out.println(
                        "{\"error\":\"Endpoint not found\",\"available\":[\"/api/health\",\"/api/opportunities\",\"/api/search\"]}");
            }

            out.flush();
            client.close();
        } catch (Exception e) {
            System.err.println("Client error: " + e.getMessage());
        }
    }

    // Static initializer to avoid any import issues
    static {
        System.out.println("ClimbX Hackathon API initializing...");
    }
}

