import random
from deep_translator import GoogleTranslator

class ResponseGenerator:
    """
    AI-based response generator that ensures polite, conversational, 
    and varied responses based on intent, emotion, and chatbot state.
    """
    
    def __init__(self, lang='en'):
        self.lang = lang
        self.translator = None
        if lang == 'hi':
            self.translator = GoogleTranslator(source='en', target='hi')

    def _tr(self, text):
        """Translates text if language is set to Hindi."""
        if self.translator and text:
            try:
                return self.translator.translate(text)
            except Exception as e:
                print(f"[ResponseGen] Translation Error: {e}")
                return text
        return text

    def translate_items(self, items):
        """Translates a list of strings."""
        if not self.translator or not items:
            return items
        return [self._tr(item) for item in items]

    TEMPLATES = {
        'greeting': [
            "Welcome to the CG Municipal Grievance Redressal Portal. I am your AI Seva Assistant. How may I assist you with your civic requirements today?",
            "Greetings from the Municipal Corporation. I am the AI Seva Assistant, dedicated to helping you resolve civic issues. Please state your requirement.",
            "Official AI Seva Assistant at your service. I can assist you in filing grievances or tracking the status of your existing requests. How may I help you?"
        ],
        'thanks': [
            "You are welcome. It is our duty to assist the citizens of Chhattisgarh.",
            "I am glad to have been of assistance. Please let me know if any further information is required.",
            "Thank you. I remain at your service for any municipal concerns."
        ],
        'goodbye': [
            "Thank you for using the CG Municipal Portal. This session is now concluded. Have a productive day.",
            "The consultation is now complete. You may return to the portal at any time for further assistance.",
            "Grievance session closed. We remain dedicated to your service. Goodbye."
        ],
        'help': [
            "I can assist you with the following: 1. Filing a new municipal grievance. 2. Tracking the progress of an existing complaint. Please select an option.",
            "To assist you better, you may choose to 'File a complaint' or 'Check status'. Which service do you require?",
            "As an official AI Assistant, I am programmed to guide you through civic reporting and tracking procedures. Please specify your need."
        ],
        'fallback': [
            "I apologize, but I did not fully comprehend your statement. Could you please specify if you wish to file a grievance or track a status?",
            "For accurate processing, please use clear terms related to municipal services such as 'file complaint' or 'check status'.",
            "I am unable to interpret that request. Please state your requirement concisely in relation to municipal services."
        ],
        'emergency_alert': [
            "🚨 **CRITICAL ALERT DETECTED** 🚨\n\nThis matter has been classified as **High Urgency/Emergency**. Local authorities are being notified immediately. Please remain in a safe location.",
            "⚠️ **OFFICIAL EMERGENCY ESCALATION** ⚠️\n\nYour report indicates an immediate threat to public safety. This has been escalated to the emergency response team. If you are in immediate danger, please also contact the local helpline directly."
        ],
        'hazard_alerts': {
            'animal_on_road': "🚨 **URGENT SAFETY ALERT: ANIMAL ON ROADWAY** 🚨\n\nA hazard involving stray animals has been identified on a transit route. This is a critical risk to motorists and public safety. **High Urgency Escalation** is active. Municipal Animal Control and Traffic Police units have been dispatched for immediate intervention.",
            'road_accident': "🚨 **CRITICAL INCIDENT ALERT: ROAD ACCIDENT** 🚨\n\nYour report concerning a vehicular accident has been prioritized for **Immediate Response**. Emergency medical services and traffic authorities are being notified for rapid deployment. Please ensure you are in a secure location and follow all official safety protocols.",
            'fire_hazard': "🚨 **LIFE-THREATENING HAZARD: FIRE/SMOKE** 🚨\n\nDetection of fire or smoke represents an immediate threat to life and property. The **Fire & Emergency Services** have been notified for priority response. **EVACUATE THE AREA IMMEDIATELY** and maintain a safe distance from the hazard point.",
            'gas_leak': "🚨 **SEVERE HAZARD ALERT: GAS LEAK** 🚨\n\nA gas leak report constitutes a critical public health and explosion risk. The **Disaster Management Cell** and emergency maintenance units are being notified. **DO NOT USE OPEN FLAMES OR OPERATE ELECTRICAL SWITCHES**. Evacuate the vicinity immediately.",
            'public_safety_risk': "🚨 **PUBLIC SAFETY EMERGENCY** 🚨\n\nYour report of a significant safety hazard has been escalated to senior municipal authorities and the local Home Department. **High-Level Coordination** is underway to mitigate this risk. Please remain vigilant and await official instructions."
        },
        'emotion_escalations': {
            'anger': (
                "🛡️ **OFFICIAL APOLOGY & ESCALATION**\n\n"
                "We sincerely apologize for the inconvenience and frustration you are experiencing. "
                "Your grievance has been identified as a **Critical Concern** due to its severity. "
                "It has been automatically escalated to the **Senior Administrative Officer** for immediate oversight and priority resolution."
            ),
            'repeated': (
                "🛡️ **PRIORITY RECOGNITION NOTICE**\n\n"
                "Our records indicate that this matter has been reported previously. We acknowledge the delay and apologize for the oversight. "
                "This case is now marked as **Highest Priority (Tier 1)**. "
                "A dedicated supervisor has been assigned to ensure this is resolved within the next official cycle."
            ),
            'distress': (
                "🛡️ **URGENT ASSISTANCE NOTICE**\n\n"
                "We recognize the distress and urgency in your report. "
                "Please be assured that your safety and well-being are our primary concern. "
                "This grievance has been flagged for **Immediate Intervention** by the specialized response unit."
            )
        },
        'closing_official': {
            'registration_success': [
                "✅ **OFFICIAL REGISTRATION SUCCESSFUL.** Reference Number **#{id}** has been generated for your grievance. Our administrative units have been notified, and transparency in resolution progress is guaranteed.",
                "Confirmed. Your grievance is now officially recorded as **#{id}**. You may track the live status via the portal. We remain committed to time-bound public service.",
                "Submission complete. Ticket **#{id}** is now active in the municipal grid. The concerned department is mandated to review and initiate corrective action immediately."
            ],
            'issue_resolved': [
                "📢 **RESOLUTION CONFIRMATION.** We are pleased to inform you that your grievance **#{id}** has been marked as **RESOLVED**. Our field teams have completed the necessary intervention. Thank you for your patience and civic cooperation.",
                "Case **#{id}** Closure Notice: The reported issue has been successfully addressed by our technicians. We hope this resolution meets your expectations for civic service."
            ],
            'feedback_request': [
                "Your experience is vital for our administrative improvement. Could you please provide a brief rating of our AI Seva Assistant's performance?",
                "How satisfied are you with the digital registration process? Your feedback helps us build a more responsive municipal corporation.",
                "We value your input. Please rate the effectiveness of this interaction to help us enhance citizen services."
            ],
            'appreciation': [
                "We appreciate your proactive role as a vigilant citizen of Chhattisgarh. Together, we ensure a better living environment for all.",
                "Thank you for bringing this matter to our official attention. Your contribution is essential for effective municipal governance.",
                "Citizen participation is the cornerstone of our administration. We thank you for your commitment to public welfare."
            ]
        }
    }

    STATE_INSTRUCTIONS = {
        'collecting_category': [
            "Please specify the department or category relevant to your grievance from the options provided.",
            "To ensure proper routing to the concerned department, please select the appropriate category.",
            "Classification is required for routing. Please select the municipal service area this issue pertains to."
        ],
        'collecting_description': [
            "Please provide a detailed and formal description of the issue you are reporting.",
            "Detailed information is necessary for the department to take action. Please describe the grievance clearly.",
            "Kindly provide a concise summary of the civic problem, including any relevant context."
        ],
        'collecting_city': [
            "Please select the Municipal Corporation under whose jurisdiction this issue falls.",
            "For regional routing, it is necessary to identify your Municipal Corporation: Raipur, Bilaspur, Durg, Bhilai, or Korba.",
            "Jurisdiction selection is mandatory. Please choose your Municipal Corporation."
        ],
        'collecting_location': [
            "To ensure rapid deployment of our field teams, may I request your permission to access your **GPS Coordinates**? Precise location data allows our technicians to reach the site faster, significantly reducing resolution time.",
            "Please provide the exact address or authorize GPS capture. Accurate geographic data is essential for our teams to investigate the grievance effectively.",
            "Identify the precise location where the issue is occurring. Authorizing location services will significantly expedite the administrative resolution process."
        ],
        'collecting_media': [
            "Would you like to provide photographic evidence or documentation to support your grievance? You may skip this step if not applicable.",
            "Providing media attachments can significantly aid the resolution process. Would you like to upload a file?",
            "Supporting documentation may be attached now. Please type 'skip' if you wish to proceed without an attachment."
        ],
        'confirming': [
            "Please review the summary above and confirm its accuracy before official submission.",
            "Verify the provided details carefully. Confirm with 'Yes' to register this grievance in our records.",
            "Is the information presented correct? Please signify your confirmation or request edits."
        ],
        'tracking_id': [
            "Please provide the official Reference Number or Case ID you wish to track.",
            "Identify the grievance by entering its unique tracking number (e.g., #101 or GRV-...).",
            "To retrieve the progress report, please input the correct complaint identification number."
        ],
        'location_services': {
            'request_permission': "To ensure rapid deployment of our field teams, may I request your permission to access your **GPS Coordinates**? This allows for automated location precision.",
            'capture_success': "📍 **Location Coordinates Confirmed.** Your precise geographic data has been integrated into the case file for immediate administrative routing.",
            'benefit_explanation': "Providing exact location data enables our municipal technicians to reach the site faster, significantly reducing the resolution time of your grievance.",
            'denied_fallback': "It appears location access was restricted. No concern—you may manually specify the address, ward number, or a nearby landmark for our records.",
            'manual_entry_prompt': "Please provide a detailed manual street address or a recognizable landmark in Chhattisgarh to proceed with the registration."
        }
    }

    def generate(self, intent, state, emotion=None, context=None):
        """
        Generates a formal and contextually relevant government-toned response.
        """
        # 1. Handle Specialized Hazards First
        if context and context.get('hazard_type'):
            hazard = context['hazard_type']
            if hazard in self.TEMPLATES['hazard_alerts']:
                return self._tr(self.TEMPLATES['hazard_alerts'][hazard])

        # 2. Handle General Emergencies
        if intent == 'emergency' or (emotion and emotion == 'critical'):
            return self._tr(self._get_random('emergency_alert'))

        # 2. State-specific instructions (Flow-driven)
        if state and state in self.STATE_INSTRUCTIONS and state != 'idle':
            response = self._get_random_state(state)
            
            # Add supportive/formal prefix if user is distressed
            if emotion in ['high_urgency', 'anger']:
                prefix = "We acknowledge the seriousness of this matter. " if emotion == 'anger' else "This request is being treated with priority. "
                response = prefix + response
                
            return self._tr(response)

        # 3. Intent-driven responses (Idle-driven)
        if intent in self.TEMPLATES:
            return self._tr(self._get_random(intent))
            
        return self._tr(self._get_random('fallback'))

    def _get_random(self, category):
        return random.choice(self.TEMPLATES.get(category, self.TEMPLATES['fallback']))

    def _get_random_state(self, state):
        return random.choice(self.STATE_INSTRUCTIONS.get(state, ["How may I assist you with your municipal requirements?"]))

    def get_confirmation_summary(self, draft):
        """Generates the formal summary for confirmation."""
        summary = f"""📋 **OFFICIAL GRIEVANCE SUMMARY REVIEW**
        
**🏢 JURISDICTION:** {draft.get('city', 'Pending Selection')}
**📍 LOCATION:** {draft.get('location', 'Auto-Capturing...')}
**📝 DESCRIPTION:** {draft.get('description', draft.get('title', 'Not specified'))}
**📂 DEPARTMENT:** {draft.get('category', 'General Services')}
**⚡ PRIORITY LEVEL:** {draft.get('priority', 'Normal')}

Does this summary accurately represent the civic grievance you wish to file?"""
        return self._tr(summary)

    def get_success_message(self, complaint_id):
        """Formal success messages after official submission."""
        template = random.choice(self.TEMPLATES['closing_official']['registration_success'])
        return self._tr(template.format(id=complaint_id))

    def get_resolution_message(self, complaint_id):
        """Formal resolution confirmation message."""
        template = random.choice(self.TEMPLATES['closing_official']['issue_resolved'])
        return self._tr(template.format(id=complaint_id))

    def get_feedback_prompt(self):
        """Official request for citizen feedback."""
        return self._tr(random.choice(self.TEMPLATES['closing_official']['feedback_request']))

    def get_appreciation_message(self):
        """Formal citizen appreciation message."""
        return self._tr(random.choice(self.TEMPLATES['closing_official']['appreciation']))

    def get_ai_vision_feedback(self, fused_results):
        """
        Explains AI vision decisions transparently to the user.
        """
        metadata = fused_results.get('fusion_metadata', {})
        label = metadata.get('top_detection')
        is_on_road = metadata.get('is_on_road', False)
        
        if not metadata.get('has_vision'):
            return self._tr("Note: No specific technical issues were identified in the attached media. Please ensure the image is clear or provide additional details textually.")

        # 1. Animal on Road Case
        animal_classes = ['Stray Animal: Cow', 'Stray Animal: Dog', 'Stray Animal: Buffalo', 'Stray Animal: Goat']
        if label in animal_classes and is_on_road:
            return self._tr(
                f"🧠 **AI VISION ANALYSIS:** A {label} has been detected directly on a transit surface. "
                "For public safety, this has been marked as **HIGH PRIORITY**. "
                "The Municipal Animal Control and Traffic Police units have been notified for immediate response."
            )
            
        # 2. Infrastructure Case
        if label and ('Pothole' in label or 'Road Crack' in label):
            return self._tr(
                f"🧠 **AI VISION ANALYSIS:** Visual evidence confirms {label}. "
                "This grievance has been categorized under **Road & Infrastructure**. "
                "The maintenance department has been assigned to assess the structural damage."
            )
            
        # 3. Sanitation Case
        if label and 'Garbage' in label:
            return self._tr(
                f"🧠 **AI VISION ANALYSIS:** An accumulation of waste ({label}) has been identified. "
                "The Sanitation Department has been notified to schedule a prompt clearance of this area."
            )

        # 4. Fallback for detected but not specified in requirements
        if label:
            return self._tr(f"🧠 **AI VISION ANALYSIS:** Visual evidence of '{label}' has been automatically documented to support your grievance.")

        return self._tr("The provided media has been analyzed and attached to your case file for administrative review.")

    def get_escalation_message(self, reason):
        """Formal notification regarding automated escalation."""
        return self._tr(
            f"🛡️ **OFFICIAL ESCALATION NOTICE**: This case has been automatically escalated to senior authorities. \n"
            f"**Reason:** {reason}"
        )

    def get_emotion_escalation_feedback(self, analysis):
        """
        Provides empathetic and formal feedback based on emotional state or repetition.
        """
        emotions = analysis.get('emotions', {})
        is_repetitive = analysis.get('is_repetitive', False)
        
        # 1. Handle Repetitive Complaints first
        if is_repetitive:
            return self._tr(self.TEMPLATES['emotion_escalations']['repeated'])
            
        # 2. Handle High Anger
        if emotions.get('Anger', 0) > 0.7:
            return self._tr(self.TEMPLATES['emotion_escalations']['anger'])
            
        # 3. Handle High Distress/Fear
        if emotions.get('Distress', 0) > 0.7 or emotions.get('Fear', 0) > 0.7:
            return self._tr(self.TEMPLATES['emotion_escalations']['distress'])
            
        return None

    def get_voice_feedback(self):
        """Formal acknowledgement for official voice note submission."""
        return self._tr(
            "🎙️ **AI VOICE ANALYSIS INITIATED**\n\n"
            "Your voice recording has been received. Our AI is currently transcribing the audio to extract "
            "official grievance details. The transcript will be integrated into your case file for administrative review."
        )
