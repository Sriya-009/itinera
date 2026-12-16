import streamlit as st, os, sys, json, requests, uuid, html
import streamlit.components.v1 as components
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from frontend.api import request
st.set_page_config(page_title="Itinera | AI Travel Agent",page_icon="✈️",layout="wide",initial_sidebar_state="expanded")
css=Path(__file__).parent/"styles.css"
st.markdown(f"<style>{css.read_text()}</style>",unsafe_allow_html=True)
if "token" not in st.session_state: st.session_state.token=None
if "email" not in st.session_state: st.session_state.email=""
if "messages" not in st.session_state: st.session_state.messages=[]
if "trip" not in st.session_state: st.session_state.trip=None
if "capabilities" not in st.session_state: st.session_state.capabilities={}
if "chat_history_loaded" not in st.session_state: st.session_state.chat_history_loaded=False
if "conversation_id" not in st.session_state: st.session_state.conversation_id="default"
if "admin_token" not in st.session_state: st.session_state.admin_token=None
if "admin_email" not in st.session_state: st.session_state.admin_email=""
if "admin_logout_warning" not in st.session_state: st.session_state.admin_logout_warning=""

def auth_screen():
    left,right=st.columns([1.05,1],gap="large")
    with left:
        st.markdown('<div class="auth-hero"><div class="eyebrow">TRAVEL BETTER, TOGETHER</div><h1>Every journey,<br>beautifully planned.</h1><p>Your intelligent travel companion for inspired itineraries, thoughtful discoveries and more confident travel planning.</p><div class="auth-points"><span>✦ Personal itineraries</span><span>↗ Live travel searches</span><span>⌖ Every detail, together</span></div></div>',unsafe_allow_html=True)
    with right:
        with st.container(border=True):
            st.markdown('<div class="auth-kicker">YOUR TRAVEL WORKSPACE</div>',unsafe_allow_html=True)
            st.subheader("Welcome to Itinera")
            st.caption("Sign in to pick up where your next adventure begins.")
            mode=st.radio("Account",["Sign in","Create account"],horizontal=True,label_visibility="collapsed")
            email=st.text_input("Email address",placeholder="you@example.com")
            password=st.text_input("Password",type="password",help="Use at least 8 characters when creating an account.")
            if st.button("Continue",type="primary",use_container_width=True):
                try:
                    data=request("POST","/auth/"+("login" if mode=="Sign in" else "register"),json={"email":email,"password":password})
                    st.session_state.token=data["token"]; st.session_state.email=data["email"]; st.session_state.messages=[]; st.session_state.chat_history_loaded=False; st.rerun()
                except Exception as e: st.error(str(e))
            st.markdown("<div class='small-muted auth-privacy'>Your trips are private to your account. API credentials remain on the server.</div>",unsafe_allow_html=True)
    if st.button("Administrator? Open the separate admin sign in",key="open_admin_login"):
        st.query_params["portal"]="admin"
        st.rerun()

def admin_auth_screen():
    if st.session_state.admin_logout_warning:
        st.warning(st.session_state.admin_logout_warning)
        st.session_state.admin_logout_warning=""
    left,right=st.columns([1.05,1],gap="large")
    with left:
        st.markdown('<div class="auth-hero admin-auth-hero"><div class="eyebrow">ITINERA ADMINISTRATION</div><h1>Operations, with clarity.</h1><p>A dedicated workspace for account oversight, persisted travel search history and system health.</p><div class="auth-points"><span>✦ Private admin access</span><span>◉ Read-only payment monitoring</span></div></div>',unsafe_allow_html=True)
    with right:
        with st.container(border=True):
            st.markdown('<div class="auth-kicker">SECURE ADMIN PORTAL</div>',unsafe_allow_html=True)
            st.subheader("Administrator sign in")
            st.caption("Admin access is separate from customer accounts.")
            email=st.text_input("Admin email",value="chapasriya08@gmail.com",key="admin_login_email")
            password=st.text_input("Admin password",type="password")
            if st.button("Sign in to admin dashboard",type="primary",use_container_width=True):
                try:
                    data=request("POST","/admin/auth/login",json={"email":email,"password":password})
                    st.session_state.admin_token=data["token"]
                    st.session_state.admin_email=data["email"]
                    st.rerun()
                except Exception as e:
                    st.error(str(e))
            st.markdown("<div class='small-muted auth-privacy'>Your admin password is verified by the API and is never stored in this interface.</div>",unsafe_allow_html=True)
    if st.button("Return to customer sign in",key="back_to_customer_login"):
        st.query_params.pop("portal",None)
        st.rerun()

def metric(label,value): st.markdown(f"<div class='metric'><div class='k'>{label}</div><div class='v'>{value}</div></div>",unsafe_allow_html=True)
def sidebar():
    with st.sidebar:
        st.markdown('<div class="brand-lockup"><span class="brand-mark">✦</span><span>itinera</span></div><div class="brand-caption">YOUR AI TRAVEL COMPANION</div>',unsafe_allow_html=True)
        pages=["Overview","Plan a trip","Itinerary studio","Discover places & map","Budget dashboard","My trips","Flights","Hotels","Destination weather","Travel documents","AI assistant","Booking drafts","My Bookings","Payments","Refunds","Notifications","Profile & settings"]
        nav_icons={"Overview":"⌂","Plan a trip":"✦","Itinerary studio":"▤","Discover places & map":"⌖","Budget dashboard":"◫","My trips":"▣","Flights":"↗","Hotels":"⌂","Destination weather":"☼","Travel documents":"▧","AI assistant":"✧","Booking drafts":"▤","My Bookings":"✓","Payments":"◉","Refunds":"↺","Notifications":"◌","Profile & settings":"⚙"}
        page=st.radio("Workspace",pages,label_visibility="collapsed",format_func=lambda item:f"{nav_icons.get(item,'•')}  {item}")
        st.divider()
        st.markdown(f'<div class="account-card"><span class="account-label">SIGNED IN</span><strong>{html.escape(st.session_state.email)}</strong></div>',unsafe_allow_html=True)
        if st.button("Sign out",use_container_width=True):
            st.session_state.token=None; st.session_state.messages=[]; st.session_state.chat_history_loaded=False; st.session_state.trip=None; st.rerun()
        st.caption("Live provider results require configured API credentials.")
    return page

def get_trips():
    try:return request("GET","/trips",st.session_state.token)
    except Exception as e: st.error(str(e)); return []
def overview():
    trips=get_trips()
    st.markdown('<div class="hero"><div style="font-size:12px;letter-spacing:3px">YOUR NEXT ADVENTURE STARTS HERE</div><h1>Travel with a little more wonder.</h1><p>One place for inspired itineraries, live travel searches and smarter planning.</p></div>',unsafe_allow_html=True)
    a,b,c=st.columns(3); 
    with a: metric("SAVED TRIPS",len(trips))
    with b: metric("TRAVEL TOOLS","Weather · Flights · Hotels")
    with c:
        try: caps=request("GET","/health/capabilities"); ai_ready=caps.get("ai_usable",caps.get("ai_configured",False))
        except Exception: ai_ready=False
        metric("AI PLANNER","Connected" if ai_ready else "Needs API key")
    st.write("")
    l,r=st.columns([1.25,.75],gap="large")
    with l:
        st.subheader("Your journeys")
        if not trips: st.info("Your travel story starts here. Create your first trip to build a personalised itinerary.")
        for t in trips[:4]:
            with st.container(border=True):
                st.markdown(f"**{t['title']}** · {t['destination']}")
                st.caption(f"{t.get('start_date','')} → {t.get('end_date','')}  ·  Budget ₹{t.get('budget',0):,}")
    with r:
        st.subheader("Quick start")
        st.markdown("<div class='panel'><b>✦ AI itinerary builder</b><p class='small-muted'>Tell us where you want to go and what you love.</p></div><div class='panel'><b>↗ Live travel search</b><p class='small-muted'>Search provider-backed flight and hotel offers.</p></div><div class='panel'><b>☼ Destination forecast</b><p class='small-muted'>Check the latest available weather forecast.</p></div>",unsafe_allow_html=True)

def plan_trip():
    st.title("Plan a new journey")
    st.caption("Generate a structured, editable itinerary and save it directly to My Trips.")
    with st.form("tripform"):
        c1,c2=st.columns(2); destination=c1.text_input("Destination",placeholder="e.g. Manali, India"); title=c2.text_input("Trip name",placeholder="e.g. Himalayan escape")
        c3,c4,c5=st.columns(3); start=c3.date_input("Start date",value=date.today()+timedelta(days=30)); end=c4.date_input("End date",value=date.today()+timedelta(days=34)); budget=c5.number_input("Total budget (INR)",min_value=0,value=50000,step=5000)
        people=st.number_input("Travellers",1,20,2); interests=st.multiselect("Travel interests",["Adventure","Nature","Food","Culture","Shopping","Relaxation","Photography","Family-friendly"],default=["Nature","Food"]); pace=st.selectbox("Travel pace",["Balanced","Relaxed","Packed"])
        submitted=st.form_submit_button("Generate structured itinerary",type="primary",use_container_width=True)
    if submitted:
        if not destination.strip(): st.error("Enter a destination."); return
        if end<start: st.error("End date must be on or after start date."); return
        payload={"title":title.strip() or f"{destination} getaway","destination":destination.strip(),"start_date":str(start),"end_date":str(end),"budget":int(budget),"travellers":int(people),"pace":pace,"interests":interests}
        with st.spinner("The AI travel agent is building a day-by-day itinerary..."):
            try:
                result=request("POST","/agent/itinerary",st.session_state.token,json=payload)
                st.session_state.trip={**payload,"activities":result["activities"],"generation_note":result.get("note","")}
            except Exception as e: st.error(str(e))
    if st.session_state.trip and st.session_state.trip.get("activities"):
        t=st.session_state.trip; st.divider(); st.subheader("Your proposed itinerary")
        st.caption(t.get("generation_note","AI-generated planning suggestions; verify details before travel."))
        for day in sorted({int(x.get('day',1)) for x in t['activities']}):
            st.markdown(f"### Day {day}")
            for activity in [x for x in t['activities'] if int(x.get('day',1))==day]:
                with st.container(border=True):
                    st.markdown(f"**{activity.get('time','')} · {activity.get('title','Activity')}**")
                    st.caption(f"📍 {activity.get('location','')} · Estimated ₹{float(activity.get('cost_inr',0)):,.0f}")
                    if activity.get('notes'): st.write(activity['notes'])
        if st.button("Save complete itinerary to My Trips",type="primary"):
            try:
                request("POST","/trips",st.session_state.token,json={"title":t["title"],"destination":t["destination"],"start_date":t["start_date"],"end_date":t["end_date"],"budget":t["budget"],"itinerary":t["activities"]})
                st.success("Trip and structured activities saved."); st.session_state.trip=None; st.rerun()
            except Exception as e: st.error(str(e))

def my_trips():
    st.title("My trips"); trips=get_trips()
    if not trips: st.info("No saved trips yet. Start by planning a journey.")
    for t in trips:
        with st.container(border=True):
            col1,col2=st.columns([4,1]); col1.markdown(f"### {t['title']}"); col1.write(f"📍 {t['destination']}  ·  {t.get('start_date','')} – {t.get('end_date','')}"); col1.caption(f"Budget: ₹{t.get('budget',0):,}")
            if col2.button("Delete",key=f"del{t['id']}"):
                try: request("DELETE",f"/trips/{t['id']}",st.session_state.token); st.rerun()
                except Exception as e: st.error(str(e))
            for item in t.get("itinerary",[]):
                with st.expander("View itinerary"): st.markdown(item.get("content",str(item)))
            with st.expander("Edit trip"):
                with st.form(f"edit_trip_{t['id']}"):
                    title=st.text_input("Trip name",t['title'],key=f"title_{t['id']}")
                    destination=st.text_input("Destination",t['destination'],key=f"dest_{t['id']}")
                    c1,c2=st.columns(2); start=c1.text_input("Start date (YYYY-MM-DD)",t.get('start_date',''),key=f"start_{t['id']}"); end=c2.text_input("End date (YYYY-MM-DD)",t.get('end_date',''),key=f"end_{t['id']}")
                    budget=st.number_input("Budget (INR)",min_value=0,value=int(t.get('budget',0)),step=500,key=f"budget_{t['id']}")
                    if st.form_submit_button("Save changes"):
                        try:
                            request("PUT",f"/trips/{t['id']}",st.session_state.token,json={"title":title,"destination":destination,"start_date":start,"end_date":end,"budget":int(budget),"itinerary":t.get('itinerary',[])})
                            st.success("Trip updated."); st.rerun()
                        except Exception as e: st.error(str(e))

def render_razorpay_checkout(payment):
    """Render Razorpay Checkout. Only the public key and short-lived order data reach the browser."""
    backend=os.getenv("BACKEND_URL","http://localhost:8000").rstrip("/")
    payload={"key":payment.get("key_id"),"amount":payment.get("amount_minor"),"currency":payment.get("currency","INR"),"order_id":payment.get("gateway_order_id"),"token":st.session_state.token,"backend":backend}
    encoded=json.dumps(payload).replace("</","<\\/")
    components.html(f"""<div style='font-family:Arial;padding:12px;border:1px solid #ddd;border-radius:12px'>
    <p><b>Complete payment securely with Razorpay</b></p><button id='pay' style='background:#145c4b;color:white;border:0;padding:12px 20px;border-radius:8px;cursor:pointer'>Pay now</button><pre id='result' style='white-space:pre-wrap'></pre>
    </div><script src='https://checkout.razorpay.com/v1/checkout.js'></script><script>
    const p={encoded}; document.getElementById('pay').onclick=()=>{{
      const rzp=new Razorpay({{key:p.key,amount:p.amount,currency:p.currency,name:'Itinera AI Travel Agent',description:'Travel booking payment',order_id:p.order_id,
      handler:async function(response){{document.getElementById('result').textContent='Verifying payment with Itinera…';try{{const r=await fetch(p.backend+'/payments/verify',{{method:'POST',headers:{{'Content-Type':'application/json','Authorization':'Bearer '+p.token}},body:JSON.stringify(response)}});const j=await r.json();document.getElementById('result').textContent=JSON.stringify(j,null,2);}}catch(e){{document.getElementById('result').textContent='Verification pending. Do not retry payment; check My Bookings and contact support if this remains pending.';}}}},
      modal:{{ondismiss:()=>{{document.getElementById('result').textContent='Checkout closed. Payment status will be updated by a verified webhook if a payment was captured.';}}}}}});rzp.open();
    }};
    </script>""",height=210,scrolling=False)

def _search_idempotency_key(state_key, parameters):
    saved=st.session_state.get(state_key)
    if not saved or saved["parameters"]!=parameters:
        saved={"key":uuid.uuid4().hex,"parameters":parameters}
        st.session_state[state_key]=saved
    return saved["key"]

def flight_page():
    st.title("Search flights")
    st.caption("Google Flights search results via SerpApi. These are indicative fares, not tickets or confirmed reservations. Use the external seller link to continue.")
    trip_type=st.radio("Journey type",["One way","Round trip"],horizontal=True)
    a,b,c=st.columns(3); origin=a.text_input("From (IATA code)","DEL").upper(); dest=b.text_input("To (IATA code)","GOI").upper(); dep=c.date_input("Departure",date.today()+timedelta(days=30))
    return_date=st.date_input("Return",dep+timedelta(days=5)) if trip_type=="Round trip" else None
    adults=st.number_input("Adults",1,9,1)
    if st.button("Search flights",type="primary"):
        if return_date and return_date<=dep: st.error("Return date must be after departure."); return
        with st.spinner("Searching Google Flights..."):
            try:
                query=f"/travel/flights?origin={origin}&destination={dest}&departure_date={dep}&adults={adults}"+(f"&return_date={return_date}" if return_date else "")
                params=(origin,dest,str(dep),str(return_date or ""),int(adults))
                key=_search_idempotency_key("flight_search_request",params)
                st.session_state.flight_offers=request("GET",query,st.session_state.token,headers={"Idempotency-Key":key}).get("offers",[])
                st.session_state.pop("flight_search_request",None)
            except Exception as e: st.error(str(e)); st.session_state.flight_offers=[]
    offers=st.session_state.get("flight_offers",[])
    if not offers: st.caption("Search results will appear here after you configure SERPAPI_API_KEY.")
    for offer in offers:
        with st.container(border=True):
            st.markdown(f"### {offer.get('airline','Airline')}")
            st.write(f"Outbound: {offer.get('departure','')} → {offer.get('arrival','')}")
            if offer.get('return_departure'):
                st.write(f"Return: {offer.get('return_departure','')} → {offer.get('return_arrival','')}")
            st.caption(f"{offer.get('stops',0)} stop(s) total · {offer.get('duration','')} minutes total journey time")
            st.metric("Provider search price",f"{offer.get('currency','—')} {offer.get('price','—')}")
            st.caption(f"Provider: {offer.get('provider','SerpApi / Google Flights')} · Indicative search result · Offer ID: {offer.get('offer_id','—')}")
            if offer.get('booking_url'):
                st.link_button('View flights and seller options on Google Flights', offer['booking_url'])
            trips=get_trips(); trip_options={f"{t['title']} (#{t['id']})":t for t in trips}
            if trips:
                with st.form(f"save_flight_{offer.get('offer_id','offer')}"):
                    trip_label=st.selectbox("Save search to trip",list(trip_options),key=f"flt_trip_{offer.get('offer_id')}")
                    notes=st.text_input("Notes",value=f"Google Flights result {offer.get('offer_id')}",key=f"flt_note_{offer.get('offer_id')}")
                    save=st.form_submit_button("Save as booking draft")
                if save:
                    try:
                        request("POST","/bookings/drafts",st.session_state.token,json={"trip_id":trip_options[trip_label]['id'],"kind":"flight","provider":"SerpApi / Google Flights","provider_reference":str(offer.get('offer_id') or ''),"amount":float(offer.get('price') or 0),"currency":offer.get('currency') or 'INR',"notes":notes})
                        st.success("Saved as a local draft. No ticket or reservation was created.")
                    except Exception as e: st.error(str(e))


def hotel_page():
    st.title("Search hotels")
    st.caption("FX-Port hotel availability search. Prices are for the whole stay and are not room-level quotes or reservations. Booking is disabled.")
    a,b,c=st.columns(3); city=a.text_input("Destination city","Goa"); ci=b.date_input("Check-in",date.today()+timedelta(days=30)); co=c.date_input("Check-out",date.today()+timedelta(days=32)); adults=st.number_input("Guests",1,9,2)
    if st.button("Search hotels",type="primary"):
        if co<=ci: st.error("Check-out must be after check-in."); return
        try:
            params=(city.strip(),str(ci),str(co),int(adults))
            key=_search_idempotency_key("hotel_search_request",params)
            st.session_state.hotel_offers=request("GET",f"/travel/hotels?city={requests_quote(city)}&check_in={ci}&check_out={co}&adults={adults}",st.session_state.token,headers={"Idempotency-Key":key}).get("offers",[])
            st.session_state.pop("hotel_search_request",None)
        except Exception as e: st.error(str(e)); st.session_state.hotel_offers=[]
    offers=st.session_state.get("hotel_offers",[])
    if not offers: st.caption("Search results require an FX-Port sandbox API key in FX_PORT_API_KEY.")
    for offer in offers:
        with st.container(border=True):
            st.markdown(f"### {offer.get('hotel','Hotel')}")
            st.write(offer.get('address','Address not provided'))
            if offer.get('star_rating') is not None: st.caption(f"Star rating: {offer.get('star_rating')}")
            st.metric("Provider search rate",f"{offer.get('currency','—')} {offer.get('price','—')}")
            st.caption(f"Provider: FX-Port · Environment: {offer.get('environment','unknown')} · Hotel ID: {offer.get('hotel_id','—')}")
            st.caption(offer.get('disclaimer','Search result only; not a reservation.'))
            trips=get_trips(); trip_options={f"{t['title']} (#{t['id']})":t for t in trips}
            if trips:
                with st.form(f"save_hotel_{offer.get('offer_id','rate')}"):
                    trip_label=st.selectbox("Save search to trip",list(trip_options),key=f"htl_trip_{offer.get('hotel_id')}_{offer.get('offer_id')}")
                    notes=st.text_input("Notes",value=f"FX-Port hotel search for {offer.get('hotel')}",key=f"htl_note_{offer.get('hotel_id')}_{offer.get('offer_id')}")
                    save=st.form_submit_button("Save as booking draft")
                if save:
                    try:
                        request("POST","/bookings/drafts",st.session_state.token,json={"trip_id":trip_options[trip_label]['id'],"kind":"hotel","provider":"FX-Port","provider_reference":str(offer.get('offer_id') or ''),"amount":float(offer.get('price') or 0),"currency":offer.get('currency') or 'INR',"notes":notes})
                        st.success("Saved as a local draft. No hotel reservation was created.")
                    except Exception as e: st.error(str(e))

def weather_page():
    st.title("Destination weather"); city=st.text_input("Destination", "Manali")
    if st.button("Get latest forecast",type="primary"):
        try:
            data=request("GET","/travel/weather?city="+requests_quote(city),st.session_state.token); loc=data["location"]; daily=data["forecast"]
            st.subheader(f"{loc['name']}, {loc['country']}")
            for i,d in enumerate(daily.get("time",[])):
                with st.container(border=True): st.write(f"**{d}**  ·  {daily['temperature_2m_min'][i]}°C – {daily['temperature_2m_max'][i]}°C  ·  Rain chance {daily['precipitation_probability_max'][i]}%")
            st.caption("Forecast supplied by Open-Meteo. Forecast horizon is limited by the provider.")
        except Exception as e: st.error(str(e))
def requests_quote(s):
    from urllib.parse import quote
    return quote(s)

def docs_page():
    st.title("Travel knowledge library"); st.write("Upload private travel guides, visa notes, destination PDFs or your own TXT/Markdown notes. Documents are indexed separately for each account.")
    upload=st.file_uploader("Add a travel document",type=["pdf","txt","md"])
    replace_existing=st.checkbox("Replace an existing document with the same filename", value=False)
    if upload is not None and st.button("Upload document",type="primary"):
        try:
            result=request("POST","/documents/upload",st.session_state.token,params={"replace":replace_existing},files={"file":(upload.name,upload.getvalue(),upload.type or "application/octet-stream")})
            st.success(f"{'Replaced' if result.get('replaced') else 'Uploaded'} {result['filename']} ({result['bytes']:,} bytes).")
        except Exception as e: st.error(str(e))
    st.subheader("Your uploaded documents")
    try:
        documents=request("GET","/documents",st.session_state.token)
        if not documents: st.caption("No documents uploaded yet.")
        for doc in documents:
            left,right=st.columns([5,1])
            left.write(f"📄 **{doc['filename']}** · {doc['bytes']:,} bytes")
            if right.button("Delete",key="delete_doc_"+doc['filename']):
                try:
                    request("DELETE","/documents/"+requests_quote(doc['filename']),st.session_state.token)
                    st.success("Document deleted. Re-index remaining documents to refresh retrieval.")
                    st.rerun()
                except Exception as e: st.error(str(e))
    except Exception as e: st.error(str(e))
    if st.button("Index / refresh travel documents",type="primary"):
        try: st.success(f"Indexed {request('POST','/documents/ingest',st.session_state.token)['chunks_indexed']} text chunks.")
        except Exception as e: st.error(str(e))
    st.info("Document indexing uses OpenAI embeddings. Uploading or deleting a document invalidates the previous search index; re-index to use the updated library.")

def chat_page():
    st.title("Your AI travel assistant"); st.caption("Your conversations are private and saved separately to your account.")
    try:
        conversations=request("GET","/agent/conversations",st.session_state.token)
    except Exception:
        conversations=[]
    ids=[x["conversation_id"] for x in conversations]
    top1,top2=st.columns([3,1])
    with top1:
        choices=["default"]+ids
        if st.session_state.conversation_id not in choices: choices.append(st.session_state.conversation_id)
        selected=st.selectbox("Conversation",choices,index=choices.index(st.session_state.conversation_id),format_func=lambda x: (next((c['preview'] for c in conversations if c['conversation_id']==x), 'General conversation' if x=='default' else x[:18])))
        if selected != st.session_state.conversation_id:
            st.session_state.conversation_id=selected; st.session_state.messages=[]; st.session_state.chat_history_loaded=False; st.rerun()
    with top2:
        if st.button("＋ New chat",use_container_width=True):
            st.session_state.conversation_id=uuid.uuid4().hex[:20]; st.session_state.messages=[]; st.session_state.chat_history_loaded=True; st.rerun()
    use_docs=st.toggle("Use my travel documents",True)
    if not st.session_state.chat_history_loaded:
        try: st.session_state.messages=request("GET",f"/agent/history?conversation_id={st.session_state.conversation_id}",st.session_state.token)
        except Exception: pass
        st.session_state.chat_history_loaded=True
    for m in st.session_state.messages:
        with st.chat_message(m["role"]): st.markdown(m["content"])
    prompt=st.chat_input("Ask your travel agent anything...")
    if prompt:
        st.session_state.messages.append({"role":"user","content":prompt})
        with st.chat_message("user"): st.markdown(prompt)
        with st.chat_message("assistant"):
            with st.spinner("Planning and checking travel tools..."):
                try:
                    response=request("POST","/agent/chat",st.session_state.token,json={"message":prompt,"use_documents":use_docs,"conversation_id":st.session_state.conversation_id})
                    answer_text=response["answer"]; mode=response.get("execution_mode", "unknown"); tools=response.get("tools_used", [])
                    provider=response.get("provider")
                    model_label=f" · Provider: {provider}" + (f" ({response['model']})" if response.get("model") else "") if provider else ""
                    st.caption(f"Execution: {mode}" + model_label + (f" · Tools: {', '.join(tools)}" if tools else ""))
                except Exception as e: answer_text=f"I couldn't reach the AI service: {e}"
                st.markdown(answer_text)
        st.session_state.messages.append({"role":"assistant","content":answer_text})


def booking_drafts():
    st.title("Booking workspace")
    st.info("These are trip-linked local drafts, not confirmed reservations or payments.")
    trips=get_trips()
    if not trips: st.warning("Create a trip before adding a booking draft."); return
    trip_labels={f"{t['title']} · {t['destination']} (#{t['id']})":t for t in trips}
    with st.expander("Create a local booking draft",expanded=True):
        with st.form("booking_draft_form"):
            selected_label=st.selectbox("Attach to trip",list(trip_labels))
            kind=st.selectbox("Type",["flight","hotel"]); provider_ref=st.text_input("Provider offer reference (optional)"); amount=st.number_input("Estimated amount",min_value=0.0,step=500.0); notes=st.text_area("Notes")
            submitted=st.form_submit_button("Save draft")
        if submitted:
            try:
                selected_trip=trip_labels[selected_label]
                saved=request("POST","/bookings/drafts",st.session_state.token,json={"trip_id":selected_trip['id'],"kind":kind,"provider":"SerpApi / Google Flights","provider_reference":provider_ref,"amount":amount,"currency":"INR","notes":notes})
                st.success(saved["message"])
            except Exception as e: st.error(str(e))
    filter_label=st.selectbox("Show drafts for",["All trips"]+list(trip_labels))
    try:
        selected_id=trip_labels[filter_label]['id'] if filter_label!="All trips" else None
        rows=request("GET",f"/bookings{('?trip_id='+str(selected_id)) if selected_id else ''}",st.session_state.token)
        if not rows: st.caption("No booking drafts for this selection.")
        trip_names={t['id']:t['title'] for t in trips}
        for row in rows:
            with st.container(border=True):
                st.markdown(f"**{row['kind'].title()} · Draft #{row['id']}**")
                st.write(f"{row['currency']} {row['amount']:,.2f} · {row['provider']}")
                st.caption(f"Trip: {trip_names.get(row.get('trip_id'),'Unassigned')} · {row['status']} — {row['notes']}")
    except Exception as e: st.error(str(e))

def destination_discovery():
    st.title("Discover destinations & explore the map")
    st.caption("Explore OpenStreetMap places with category markers and optional driving directions.")
    a,b=st.columns([2,1]); city=a.text_input("Destination city", "Goa"); category=b.selectbox("Explore",["Attractions","Restaurants","Hotels"])
    category_key={"Attractions":"attraction","Restaurants":"restaurant","Hotels":"hotel"}[category]
    if st.button("Discover places",type="primary"):
        with st.spinner("Finding places around your destination..."):
            try: st.session_state.discovered=request("GET",f"/travel/places?city={requests_quote(city)}&category={category_key}",st.session_state.token)
            except Exception as e: st.error(str(e)); st.session_state.discovered=None
    data=st.session_state.get("discovered")
    if data:
        loc=data.get("location",{}); st.subheader(f"{loc.get('name',city)}, {loc.get('country','')}")
        places=data.get("places",[])
        if places:
            try:
                import folium
                import html
                from streamlit_folium import st_folium
                center=[float(loc.get('latitude',places[0]['latitude'])),float(loc.get('longitude',places[0]['longitude']))]
                fmap=folium.Map(location=center,zoom_start=12,control_scale=True)
                colors={'attraction':'blue','restaurant':'orange','hotel':'green'}
                for place in places:
                    popup=f"<b>{html.escape(str(place.get('name','Place')))}</b><br>{html.escape(str(place.get('category','')).title())}<br>{html.escape(str(place.get('address','')))}"
                    folium.Marker([place['latitude'],place['longitude']],tooltip=place.get('name','Place'),popup=folium.Popup(popup,max_width=260),icon=folium.Icon(color=colors.get(place.get('category'),'blue'),icon='info-sign')).add_to(fmap)
                route_col1,route_col2=st.columns(2)
                names=[f"{p['name']} · {i+1}" for i,p in enumerate(places)]
                origin_name=route_col1.selectbox("Route from",names,key="map_route_from")
                dest_name=route_col2.selectbox("Route to",names,index=min(1,len(names)-1),key="map_route_to")
                if st.button("Show driving route",disabled=len(places)<2):
                    p1=places[names.index(origin_name)]; p2=places[names.index(dest_name)]
                    if p1 is p2: st.warning("Choose two different places.")
                    else:
                        try:
                            route=request("GET",f"/travel/route?start_lat={p1['latitude']}&start_lon={p1['longitude']}&end_lat={p2['latitude']}&end_lon={p2['longitude']}",st.session_state.token)
                            coords=[[lat,lon] for lon,lat in route['geometry']['coordinates']]
                            folium.PolyLine(coords,color='#147d64',weight=5,opacity=.85,tooltip=f"{route['distance_km']} km · {route['duration_minutes']} min (estimate)").add_to(fmap)
                            st.success(f"Driving route estimate: {route['distance_km']} km · {route['duration_minutes']} minutes. Traffic not included.")
                        except Exception as e: st.error(str(e))
                st_folium(fmap,use_container_width=True,height=500,returned_objects=[])
            except ImportError:
                st.warning("Install the map extras with pip install folium streamlit-folium to display interactive maps.")
            for p in places:
                with st.container(border=True):
                    st.markdown(f"**{p['name']}** · {p['category'].title()}")
                    if p.get("address"): st.caption(p["address"])
                    if p.get("website"): st.markdown(f"[Website]({p['website']})")
        else: st.info("No mapped places were returned. Try another nearby city or category.")
        st.caption(data.get("attribution", "Map data provider: OpenStreetMap"))

def itinerary_studio():
    st.title("Interactive itinerary studio")
    trips=get_trips()
    if not trips: st.info("Save a trip first, then build its day-by-day activity plan here."); return
    labels={f"{t['title']} · {t['destination']} (#{t['id']})":t for t in trips}
    chosen=st.selectbox("Choose a trip",list(labels)); trip=labels[chosen]; items=trip.get("itinerary",[])
    def save_items(updated,success_message):
        payload={"title":trip['title'],"destination":trip['destination'],"start_date":trip.get('start_date',''),"end_date":trip.get('end_date',''),"budget":trip.get('budget',0),"itinerary":updated}
        request("PUT",f"/trips/{trip['id']}",st.session_state.token,json=payload)
        st.success(success_message); st.rerun()
    if items:
        st.subheader("Current itinerary")
        for i,item in enumerate(items):
            with st.container(border=True):
                if 'day' not in item or 'title' not in item:
                    st.markdown(f"**{item.get('type','Saved itinerary note')}**")
                    st.write(item.get('content',str(item)))
                    st.caption("This is a legacy text entry. Generate or add structured activities to edit them individually.")
                    continue
                st.markdown(f"**Day {item.get('day','—')} · {item.get('time','')} · {item.get('title','Activity')}**")
                if item.get('location'): st.caption("📍 "+item['location'])
                if item.get('notes'): st.write(item['notes'])
                st.caption(f"Estimated cost: ₹{float(item.get('cost_inr',0) or 0):,.0f}")
                with st.expander("Edit this activity"):
                    with st.form(f"edit_activity_{trip['id']}_{i}"):
                        c1,c2,c3=st.columns(3); edit_day=c1.number_input("Day",min_value=1,max_value=max(1,(date.fromisoformat(trip['end_date'])-date.fromisoformat(trip['start_date'])).days+1) if trip.get('start_date') and trip.get('end_date') else 90,value=int(item.get('day',1)),key=f"ed_{i}"); edit_time=c2.text_input("Time (HH:MM)",value=item.get('time',''),key=f"et_{i}"); edit_cost=c3.number_input("Cost (₹)",min_value=0.0,value=float(item.get('cost_inr',0) or 0),step=100.0,key=f"ec_{i}")
                        edit_title=st.text_input("Activity name",value=item.get('title',''),key=f"en_{i}"); edit_location=st.text_input("Location",value=item.get('location',''),key=f"el_{i}"); edit_notes=st.text_area("Notes",value=item.get('notes',''),key=f"ex_{i}")
                        if st.form_submit_button("Save activity changes",type="primary"):
                            if not edit_title.strip(): st.error("Activity name is required.")
                            elif edit_time.strip() and not __import__('re').fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',edit_time.strip()): st.error("Use 24-hour HH:MM time, for example 09:30.")
                            else:
                                updated=list(items); updated[i]={**item,"day":int(edit_day),"time":edit_time.strip(),"title":edit_title.strip(),"location":edit_location.strip(),"cost_inr":float(edit_cost),"notes":edit_notes.strip()}
                                try: save_items(updated,"Activity updated.")
                                except Exception as e: st.error(str(e))
                if st.button("Delete activity",key=f"delete_activity_{trip['id']}_{i}"):
                    updated=list(items); updated.pop(i)
                    try: save_items(updated,"Activity deleted.")
                    except Exception as e: st.error(str(e))
    else: st.info("No structured activities yet. Add your first activity below.")
    structured=[(i,x) for i,x in enumerate(items) if isinstance(x,dict) and 'day' in x and 'title' in x]
    if structured:
        with st.expander("Link an activity to a booking to avoid duplicate budget estimates"):
            try:
                drafts=request("GET",f"/bookings?trip_id={trip['id']}",st.session_state.token)
                provider_bookings=[x for x in request("GET","/bookings/all",st.session_state.token) if x.get('trip_id')==trip['id']]
                choices=[]
                for row in drafts: choices.append((f"Draft #{row['id']} · {row['kind']} · {row['amount']} {row['currency']}","draft",row['id']))
                for row in provider_bookings: choices.append((f"{row['kind']} #{row['id']} · {row['status']}",row['kind'],row['id']))
                if choices:
                    with st.form(f"link_activity_booking_{trip['id']}"):
                        activity_index=st.selectbox("Activity",structured,format_func=lambda pair:f"Day {pair[1].get('day')} · {pair[1].get('title')}",key=f"link_act_{trip['id']}")
                        booking_choice=st.selectbox("Booking",choices,format_func=lambda x:x[0],key=f"link_book_{trip['id']}")
                        link_submit=st.form_submit_button("Link activity and booking")
                    if link_submit:
                        result=request("POST",f"/trips/{trip['id']}/activities/{activity_index[0]}/link-booking?booking_kind={booking_choice[1]}&booking_id={booking_choice[2]}",st.session_state.token)
                        st.success(result.get('message','Activity linked.')); st.rerun()
                else: st.caption("No booking records are available for this trip yet.")
            except Exception as e: st.warning(f"Could not load trip bookings: {e}")
    with st.expander("Ask AI to modify this saved itinerary"):
        with st.form(f"ai_modify_trip_{trip['id']}"):
            instruction=st.text_area("What should change?",placeholder="Make day 2 more adventurous, reduce costs, and add a local food experience.")
            modify=st.form_submit_button("Modify saved itinerary with AI")
        if modify:
            if len(instruction.strip())<3: st.error("Describe the change you want.")
            else:
                try:
                    result=request("POST",f"/agent/itinerary/{trip['id']}/modify",st.session_state.token,json={"instruction":instruction.strip()})
                    st.success(result.get("message","Itinerary updated.")); st.rerun()
                except Exception as e: st.error(str(e))
    st.subheader("Add an activity")
    duration=(date.fromisoformat(trip['end_date'])-date.fromisoformat(trip['start_date'])).days+1 if trip.get('start_date') and trip.get('end_date') else 90
    with st.form(f"add_activity_{trip['id']}"):
        c1,c2,c3=st.columns(3); day=c1.number_input("Day",min_value=1,max_value=max(1,min(90,duration)),value=1); time_value=c2.text_input("Time (HH:MM)",placeholder="09:30"); cost=c3.number_input("Estimated cost (₹)",min_value=0.0,step=100.0)
        title=st.text_input("Activity name",placeholder="Visit Fort Aguada"); location=st.text_input("Location",placeholder="Candolim, Goa"); notes=st.text_area("Notes",placeholder="Transport, booking notes, duration...")
        add=st.form_submit_button("Add to itinerary",type="primary")
    if add:
        updated=list(items)+[{"day":int(day),"time":time_value.strip(),"title":title.strip(),"location":location.strip(),"cost_inr":float(cost),"notes":notes.strip()}]
        try: save_items(updated,"Activity saved to your trip.")
        except Exception as e: st.error(str(e))

def budget_dashboard():
    st.title("Trip budget dashboard")
    trips=get_trips()
    if not trips: st.info("Save a trip to see its budget overview."); return
    selected=st.selectbox("Trip",trips,format_func=lambda t:f"{t['title']} · {t['destination']}")
    try: data=request("GET",f"/trips/{selected['id']}/budget",st.session_state.token)
    except Exception as e: st.error(str(e)); return
    planned=float(data.get('planned_budget') or 0)
    cols=st.columns(4)
    cols[0].metric("Planned budget",f"₹{planned:,.0f}")
    cols[1].metric("Activity estimates",f"₹{data.get('estimated_activities',0):,.0f}")
    cols[2].metric("Booking drafts",f"₹{data.get('booking_drafts',0):,.0f}")
    cols[3].metric("Confirmed bookings",f"₹{data.get('confirmed_bookings',0):,.0f}")
    pcol,qcol,rcol=st.columns(3); pcol.metric("Paid bookings",f"₹{data.get('paid_bookings',0):,.0f}"); qcol.metric("Remaining after estimates",f"₹{data['remaining_after_estimates']:,.0f}" if data.get('remaining_after_estimates') is not None else "Set a budget"); rcol.metric("Remaining after paid",f"₹{data['remaining_after_paid']:,.0f}" if data.get('remaining_after_paid') is not None else "Set a budget")
    if planned: st.progress(min(1.0,(data.get('estimated_activities',0)+data.get('booking_drafts',0))/planned),text="Planning estimate against trip budget")
    st.caption(data.get('note','Estimates, confirmed bookings and captured payments are shown separately.'))

def my_bookings_page():
    st.title("My bookings")
    try: rows=request("GET","/bookings/all",st.session_state.token)
    except Exception as e: st.error(str(e)); return
    if not rows: st.info("No provider booking records yet. Search and select a live offer to begin.")
    for row in rows:
        with st.container(border=True):
            st.markdown(f"**{row['kind'].title()} booking #{row['id']}** · {row['status']}")
            st.write(f"{row['currency']} {row['amount']:,.2f} · Provider reference: {row.get('provider_reference') or row.get('provider_order_id') or 'Pending'}")
            if row['kind']=='flight' and row.get('provider_order_id') and st.button("Refresh provider order",key=f"refresh_flight_{row['id']}"):
                try: st.info(request("POST",f"/bookings/flight/{row['id']}/refresh",st.session_state.token))
                except Exception as e: st.error(str(e))
            if row['status'] in {'confirmed','ticketed','reserved'} and st.button("Request provider cancellation",key=f"cancel_{row['kind']}_{row['id']}"):
                try: st.success(request("POST",f"/bookings/{row['kind']}/{row['id']}/cancel",st.session_state.token).get('message','Cancellation submitted.')); st.rerun()
                except Exception as e: st.error(str(e))
            with st.expander("Status history"):
                try: st.json(request("GET",f"/bookings/{row['kind']}/{row['id']}/history",st.session_state.token))
                except Exception as e: st.error(str(e))

def payments_page():
    st.title("Payment history")
    try: rows=request("GET","/payments",st.session_state.token)
    except Exception as e: st.error(str(e)); return
    if not rows: st.info("No payment orders yet.")
    for row in rows:
        with st.container(border=True):
            st.markdown(f"**Payment #{row['id']}** · {row['status']}")
            st.write(f"{row['currency']} {row['amount']:,.2f} · Order {row['gateway_order_id']}")
            st.caption("A captured payment does not itself confirm a flight or hotel reservation; provider status is shown separately.")

def refunds_page():
    st.title("Refund management")
    try: payments=request("GET","/payments",st.session_state.token); refunds=request("GET","/refunds",st.session_state.token)
    except Exception as e: st.error(str(e)); return
    eligible=[p for p in payments if p.get('status') in {'fulfilled','captured','refund_pending','partially_refunded'} and p.get('gateway_payment_id')]
    if eligible:
        with st.form("refund_request"):
            selected=st.selectbox("Payment",eligible,format_func=lambda p:f"Payment #{p['id']} · {p['currency']} {p['amount']:,.2f} · {p['status']}")
            reason=st.text_input("Reason","Customer requested refund")
            if st.form_submit_button("Request full refund"):
                try: st.success(request("POST","/refunds",st.session_state.token,json={"payment_id":selected['id'],"reason":reason})); st.rerun()
                except Exception as e: st.error(str(e))
    else: st.info("No eligible captured payment is available for refund.")
    st.subheader("Refund requests")
    for r in refunds: st.write(f"Refund #{r['id']} · {r['currency'] if 'currency' in r else 'INR'} {r['amount']:,.2f} · {r['status']} · {r['reason']}")

def notifications_page():
    st.title("Notifications")
    try: rows=request("GET","/notifications",st.session_state.token)
    except Exception as e: st.error(str(e)); return
    if not rows: st.info("No notifications yet.")
    for row in rows:
        with st.container(border=True):
            st.markdown(f"**{row['title']}** · {'Read' if row['read'] else 'New'}")
            st.write(row['message']); st.caption(f"{row['category']} · {row.get('created_at','')}")
            if not row['read'] and st.button("Mark as read",key=f"read_{row['id']}"):
                try: request("POST",f"/notifications/{row['id']}/read",st.session_state.token); st.rerun()
                except Exception as e: st.error(str(e))

def admin_operations_page():
    st.title("Admin operations")
    st.caption("Restricted operational view. Every endpoint verifies the separate admin session.")
    refund_operations_enabled=False
    try:
        summary=request("GET","/admin/operations/summary",st.session_state.admin_token)
        refund_operations_enabled=bool(summary.get("live_switches",{}).get("razorpay_checkout"))
        c1,c2,c3=st.columns(3)
        c1.metric("Webhook failures",summary.get('webhooks',{}).get('failed',0))
        c2.metric("Refunds needing attention",summary.get('refunds',{}).get('manual_review_required',0)+summary.get('refunds',{}).get('failed',0))
        c3.metric("Background jobs pending",summary.get('jobs',{}).get('pending',0)+summary.get('jobs',{}).get('retry',0))
        with st.expander("Full operational counters",expanded=True): st.json(summary)
    except Exception as e: st.error(f"Admin summary unavailable: {e}"); return
    if st.button("Queue expired-webhook recovery",type="primary"):
        try: st.success(request("POST","/admin/operations/recover-webhooks",st.session_state.admin_token)); st.rerun()
        except Exception as e: st.error(str(e))
    st.subheader("Payment reconciliation")
    try: st.dataframe(request("GET","/admin/payments/reconciliation",st.session_state.admin_token),use_container_width=True)
    except Exception as e: st.error(str(e))
    st.subheader("Booking reconciliation")
    try:
        bookings=request("GET","/admin/bookings/reconciliation",st.session_state.admin_token)
        st.dataframe(bookings,use_container_width=True)
        flight_ids=[b['booking_id'] for b in bookings if b['kind']=='flight' and b.get('provider_order_id')]
        if flight_ids:
            selected=st.selectbox("Flight booking for read-only provider lookup",flight_ids)
            if st.button("Look up provider order"):
                try: st.json(request("POST",f"/admin/bookings/flight/{selected}/provider-lookup",st.session_state.admin_token))
                except Exception as e: st.error(str(e))
    except Exception as e: st.error(str(e))
    st.subheader("Refunds requiring review")
    if not refund_operations_enabled:
        st.info("Razorpay payment and refund operations are disabled. Existing records are shown for monitoring only.")
    try:
        refunds=request("GET","/admin/refunds",st.session_state.admin_token)
        for refund in refunds:
            with st.container(border=True):
                st.write(f"Refund #{refund['refund_id']} · Payment #{refund['payment_id']} · ₹{refund['amount_minor']/100:,.2f} · {refund['status']}")
                if refund_operations_enabled and refund['status'] in {'failed','manual_review_required'} and st.button("Retry same refund request",key=f"admin_refund_retry_{refund['refund_id']}"):
                    try: st.json(request("POST",f"/admin/refunds/{refund['refund_id']}/retry",st.session_state.admin_token)); st.rerun()
                    except Exception as e: st.error(str(e))
    except Exception as e: st.error(str(e))


def _set_admin_offset(key,value):
    st.session_state[key]=value

def _admin_fetch_page(state_key,path,filters):
    limit=25
    offset_key=f"{state_key}_offset"
    filter_key=f"{state_key}_filters"
    signature=tuple(sorted((key,str(value)) for key,value in filters.items()))
    if st.session_state.get(filter_key)!=signature:
        st.session_state[filter_key]=signature
        st.session_state[offset_key]=0
    offset=st.session_state.get(offset_key,0)
    params={key:value for key,value in filters.items() if value is not None and value!=""}
    params.update({"limit":limit,"offset":offset})
    return request("GET",path,st.session_state.admin_token,params=params),offset,limit

def _admin_pagination(data,state_key,offset,limit):
    previous,next_page=st.columns([1,1])
    with previous:
        st.button(
            "Previous",
            key=f"{state_key}_previous",
            disabled=offset<=0,
            on_click=_set_admin_offset,
            args=(f"{state_key}_offset",max(0,offset-limit)),
        )
    with next_page:
        st.button(
            "Next",
            key=f"{state_key}_next",
            disabled=offset+limit>=data.get("total",0),
            on_click=_set_admin_offset,
            args=(f"{state_key}_offset",offset+limit),
        )
    st.caption(f"Showing {offset+1 if data.get('items') else 0}–{min(offset+limit,data.get('total',0))} of {data.get('total',0)} records")

def admin_overview_page():
    st.title("Admin overview")
    try:
        data=request("GET","/admin/dashboard/overview",st.session_state.admin_token)
    except Exception as e:
        st.error(f"Could not load admin overview: {e}")
        return
    metric_keys=[
        ("Registered users","total_registered_users"),
        ("Flight searches","total_flight_searches"),
        ("Hotel searches","total_hotel_searches"),
        ("Booking records","total_booking_records"),
        ("Confirmed bookings","confirmed_bookings"),
        ("Pending drafts","pending_booking_drafts"),
        ("Failed attempts","failed_booking_attempts"),
    ]
    for start in range(0,len(metric_keys),4):
        cols=st.columns(min(4,len(metric_keys)-start))
        for column,(label,key) in zip(cols,metric_keys[start:start+4]):
            column.metric(label,data.get(key,0))
    st.info(data.get("search_history_note","Search history availability depends on persistence start date."))
    st.subheader("Recent recorded activity")
    activity=data.get("recent_activity",[])
    if activity:
        st.dataframe(activity,use_container_width=True,hide_index=True)
    else:
        st.caption("No recorded account, trip, search or booking activity yet.")

def admin_users_page():
    st.title("User management")
    query=st.text_input("Search by email")
    try:
        data,offset,limit=_admin_fetch_page("users","/admin/users",{"q":query.strip()})
    except Exception as e:
        st.error(f"Could not load users: {e}")
        return
    st.dataframe(data.get("items",[]),use_container_width=True,hide_index=True)
    _admin_pagination(data,"users",offset,limit)
    users=data.get("items",[])
    if users:
        selected=st.selectbox("View user details",users,format_func=lambda row:f"{row['email']} · ID {row['id']}")
        if st.button("Load user details",key="load_admin_user_detail"):
            try:
                details=request("GET",f"/admin/users/{selected['id']}",st.session_state.admin_token)
                st.subheader(f"Account · {details['email']}")
                left,right=st.columns(2)
                left.write(f"User ID: {details['id']}")
                left.write(f"Registered: {details.get('registered_at') or '—'}")
                right.write(f"Account status: {details.get('account_status') or 'Not tracked'}")
                right.write(f"Searches: {details.get('flight_search_count',0)} flight · {details.get('hotel_search_count',0)} hotel")
                st.dataframe(details.get("trips",[]),use_container_width=True,hide_index=True)
            except Exception as e:
                st.error(f"Could not load user details: {e}")
    st.caption("Names and account status are not stored by the current user model. Authentication credentials are never included.")

def admin_flight_searches_page():
    st.title("Flight search history")
    st.caption("Persisted SerpApi / Google Flights search records. Results are indicative and are not ticket bookings.")
    first,second,third=st.columns(3)
    query=first.text_input("Search email or route")
    origin=second.text_input("Origin IATA",max_chars=3).strip().upper()
    destination=third.text_input("Destination IATA",max_chars=3).strip().upper()
    if origin and len(origin)!=3 or destination and len(destination)!=3:
        st.info("Enter a complete three-letter IATA code to filter by route.")
        return
    filters={"q":query.strip(),"origin":origin or None,"destination":destination or None}
    try:
        data,offset,limit=_admin_fetch_page("flight_searches","/admin/flights/search-history",filters)
    except Exception as e:
        st.error(f"Could not load flight search history: {e}")
        return
    rows=data.get("items",[])
    st.dataframe([{key:value for key,value in row.items() if key!="results"} for row in rows],use_container_width=True,hide_index=True)
    _admin_pagination(data,"flight_searches",offset,limit)
    if rows:
        selected=st.selectbox("Inspect saved result summary",rows,format_func=lambda row:f"#{row['id']} · {row['origin']} → {row['destination']} · {row['user_email']}")
        results=selected.get("results",[])
        st.caption(f"{selected['result_count']} provider results were saved with this search.")
        if results:
            st.dataframe(results,use_container_width=True,hide_index=True)
        else:
            st.caption("No provider offers were returned for this search.")

def admin_hotel_searches_page():
    st.title("Hotel search history")
    st.caption("Persisted FX-Port availability searches. Search results are not reservations.")
    first,second=st.columns([1,2])
    query=first.text_input("Search email or destination")
    city=second.text_input("Filter destination city")
    try:
        data,offset,limit=_admin_fetch_page("hotel_searches","/admin/hotels/search-history",{"q":query.strip(),"city":city.strip()})
    except Exception as e:
        st.error(f"Could not load hotel search history: {e}")
        return
    rows=data.get("items",[])
    st.dataframe([{key:value for key,value in row.items() if key!="results"} for row in rows],use_container_width=True,hide_index=True)
    _admin_pagination(data,"hotel_searches",offset,limit)
    if rows:
        selected=st.selectbox("Inspect saved result summary",rows,format_func=lambda row:f"#{row['id']} · {row['city']} · {row['user_email']}")
        results=selected.get("results",[])
        st.caption(f"{selected['result_count']} provider results were saved with this search.")
        if results:
            st.dataframe(results,use_container_width=True,hide_index=True)
        else:
            st.caption("No hotel results were returned for this search.")

def admin_bookings_page():
    st.title("Booking records")
    st.caption("Searches, local drafts and provider booking records are separate data. Only provider booking records can carry a provider status.")
    first,second,third=st.columns(3)
    kind=first.selectbox("Record type",["draft","flight","hotel"],format_func=lambda value:{"draft":"Booking drafts","flight":"Flight booking records","hotel":"Hotel booking records"}[value])
    status=second.text_input("Filter exact status")
    query=third.text_input("Search by user, provider or trip")
    try:
        data,offset,limit=_admin_fetch_page("booking_records","/admin/bookings",{"kind":kind,"status":status.strip(),"q":query.strip()})
    except Exception as e:
        st.error(f"Could not load booking records: {e}")
        return
    rows=data.get("items",[])
    st.dataframe([{key:value for key,value in row.items() if key!="travel_details"} for row in rows],use_container_width=True,hide_index=True)
    _admin_pagination(data,"booking_records",offset,limit)
    if rows:
        selected=st.selectbox("Travel details",rows,format_func=lambda row:f"#{row['id']} · {row['user_email']} · {row['status']}")
        st.json(selected.get("travel_details",{}))
        if selected.get("record_type")=="booking_draft":
            st.info("This is a local draft, not a confirmed reservation.")
        elif not selected.get("confirmed"):
            st.info("This provider record is not in a confirmed, ticketed or reserved status.")

def admin_payments_page():
    st.title("Payment and refund monitoring")
    st.info("Read-only monitoring of persisted records. Payment checkout and refund actions are not available in this dashboard.")
    st.subheader("Payment records")
    try:
        payments,offset,limit=_admin_fetch_page("payment_records","/admin/payments",{})
        st.dataframe(payments.get("items",[]),use_container_width=True,hide_index=True)
        _admin_pagination(payments,"payment_records",offset,limit)
    except Exception as e:
        st.error(f"Could not load payment records: {e}")
    st.subheader("Refund records")
    try:
        refunds,offset,limit=_admin_fetch_page("refund_records","/admin/refunds/records",{})
        st.dataframe(refunds.get("items",[]),use_container_width=True,hide_index=True)
        _admin_pagination(refunds,"refund_records",offset,limit)
    except Exception as e:
        st.error(f"Could not load refund records: {e}")

def admin_system_health_page():
    st.title("System health")
    try:
        checks=request("GET","/admin/system/health",st.session_state.admin_token)
    except Exception as e:
        st.error(f"Could not load system health: {e}")
        return
    rows=[]
    for key,label in (("backend","Backend"),("database","Database"),("redis","Redis"),("celery_worker","Celery worker"),("celery_beat","Celery Beat")):
        item=checks.get(key,{})
        rows.append({"Component":label,"Status":"Healthy" if item.get("healthy") else "Unavailable"})
    for key,label in (("ai_provider","AI provider"),("flight_provider","Flight provider"),("hotel_provider","Hotel provider")):
        item=checks.get(key,{})
        rows.append({"Component":label,"Status":"Configured" if item.get("configured") else "Not configured"})
    rows.append({"Component":"Razorpay checkout","Status":"Enabled" if checks.get("razorpay",{}).get("checkout_enabled") else "Disabled"})
    st.dataframe(rows,use_container_width=True,hide_index=True)
    st.caption("Provider health reports configuration only; external provider reachability is not probed.")

def admin_dashboard_page():
    pages={
        "Overview":admin_overview_page,
        "Users":admin_users_page,
        "Flight searches":admin_flight_searches_page,
        "Hotel searches":admin_hotel_searches_page,
        "Booking records":admin_bookings_page,
        "Payments & refunds":admin_payments_page,
        "System health":admin_system_health_page,
        "Operations":admin_operations_page,
    }
    with st.sidebar:
        st.markdown('<div class="brand-lockup"><span class="brand-mark">✦</span><span>itinera</span></div><div class="brand-caption">ADMIN CONSOLE</div>',unsafe_allow_html=True)
        selected=st.radio("Admin workspace",list(pages),key="admin_workspace",label_visibility="collapsed")
        st.divider()
        st.markdown(f'<div class="account-card"><span class="account-label">ADMINISTRATOR</span><strong>{html.escape(st.session_state.admin_email)}</strong></div>',unsafe_allow_html=True)
        if st.button("Sign out of admin",use_container_width=True,key="admin_sign_out"):
            try:
                request("POST","/admin/auth/logout",st.session_state.admin_token)
                st.session_state.admin_logout_warning=""
            except Exception:
                st.session_state.admin_logout_warning="The API could not confirm server-side logout. The local session was cleared; the token expires automatically."
            st.session_state.admin_token=None
            st.session_state.admin_email=""
            st.query_params["portal"]="admin"
            st.rerun()
    pages[selected]()

def profile_page():
    st.title("Profile & settings")
    st.subheader("Account")
    st.write("Signed in as",f"**{st.session_state.email}**")
    st.caption("Account email and authentication are managed by the Itinera API.")
    try: saved=request("GET","/profile/preferences",st.session_state.token)
    except Exception as e: saved={"pace":"Balanced","currency":"INR","interests":[]}; st.warning(f"Could not load saved preferences: {e}")
    st.subheader("Planning preferences")
    with st.form("profile_preferences"):
        pace=st.selectbox("Preferred travel pace",["Balanced","Relaxed","Packed"],index=["Balanced","Relaxed","Packed"].index(saved.get('pace','Balanced')))
        currencies=["INR","USD","EUR","GBP"]
        currency=st.selectbox("Display currency",currencies,index=currencies.index(saved.get('currency','INR')) if saved.get('currency') in currencies else 0)
        options=["Nature","Adventure","Food","Culture","Shopping","Photography","Family-friendly","Wellness"]
        interests=st.multiselect("Interests",options,default=[x for x in saved.get('interests',[]) if x in options])
        if st.form_submit_button("Save preferences",type="primary"):
            try:
                result=request("PUT","/profile/preferences",st.session_state.token,json={"pace":pace,"currency":currency,"interests":interests})
                st.success("Preferences saved to your account. They will be available after signing in again.")
            except Exception as e: st.error(str(e))
    if st.button("Sign out",type="secondary"):
        st.session_state.token=None; st.session_state.messages=[]; st.session_state.chat_history_loaded=False; st.session_state.trip=None; st.rerun()


if st.query_params.get("portal")=="admin":
    if not st.session_state.admin_token: admin_auth_screen()
    else: admin_dashboard_page()
elif not st.session_state.token: auth_screen()
else:
    page=sidebar()
    {"Overview":overview,"Plan a trip":plan_trip,"Itinerary studio":itinerary_studio,"Discover places & map":destination_discovery,"Budget dashboard":budget_dashboard,"My trips":my_trips,"Flights":flight_page,"Hotels":hotel_page,"Destination weather":weather_page,"Travel documents":docs_page,"AI assistant":chat_page,"Booking drafts":booking_drafts,"My Bookings":my_bookings_page,"Payments":payments_page,"Refunds":refunds_page,"Notifications":notifications_page,"Profile & settings":profile_page}[page]()
