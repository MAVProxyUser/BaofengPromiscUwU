// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Kevin Finisterre
// Included by ui_menus.c: the PromiscUwU sender's small front-panel workflow.
#if CONFIG_DMR

enum { PM_HZ, PM_CC, PM_TS, PM_STATION, PM_TG, PM_SOURCE, PM_PAYLOAD, PM_SEND, PM_FW, PM_COUNT };
static struct { uint32_t value[6]; uint8_t mode; } pm;
static bool pm_editing;
static bool pm_unlocked[2];
static uint8_t pm_unlock_kind, pm_pending_mode;
static uint32_t pm_password;
static uint8_t pm_password_digits;
static bool pm_auth_send;
static ui_event_t pm_auth_event;
bool ui_payload_unlocked(bool groan) { return pm_unlocked[groan?1:0]; }
void ui_promisc_cancel_auth(void) { pm_auth_send=false;pm_password=0;pm_password_digits=0; }
static void pm_unlock(uint8_t kind, uint8_t mode) { ui_promisc_cancel_auth();pm_unlock_kind=kind;pm_pending_mode=mode;ui_push(SCR_PROMISC_UNLOCK,0); }
bool ui_promisc_require_payload(uint32_t id,uint32_t tg,uint8_t cc,uint8_t ts,uint32_t hz,uint8_t mode) {
 if(pm_unlocked[1])return true;
 if(ui_frame()->scr==SCR_PROMISC_UNLOCK){ui_toast("Unlock or cancel first");return false;}
 pm_unlock(1,mode);pm_auth_event=(ui_event_t){.id=id,.ms=hz,.promisc={.tg=tg,.cc=cc,.ts=ts,.mode=mode}};pm_auth_send=true;return false;
}
bool ui_promisc_require_groan(uint32_t id,uint32_t tg,uint8_t cc,uint8_t ts,uint32_t hz,bool voice){return ui_promisc_require_payload(id,tg,cc,ts,hz,voice?4:3);}
static bool pm_needs_groan(uint8_t mode){return mode==3||mode==4||mode==7||mode==8||mode==9;}
static uint32_t pm_typed;
static uint8_t pm_digits, pm_cursor;
static ui_recent_t pm_heard[UI_RECENT_MAX];
static uint8_t pm_heard_count;
static const char *const pm_modes[] = { "UwU", "UwU + moan", "Moan only", "Groan LED", "UwU + groan", "CPS UwU", "CPS UwU + moan", "CPS UwU + groan", "QR Code", "UwU + QR Code" };
static const char *const pm_labels[] = { "Freq MHz", "Color code", "Timeslot", "Target ID",
	"Voice talkgroup", "My source ID", "Payload", "Send now", "Groan firmware" };

static void pm_stop_scan(void)
{
	ui_promisc_scan(false);
}
static void pm_defaults(void)
{
	const radio_view_t *v = ui_view();
	pm.value[PM_HZ] = v->ch.rx_hz;
	pm.value[PM_CC] = v->dmr.cc <= 15 ? v->dmr.cc : 1;
	pm.value[PM_TS] = v->dmr.ts ? v->dmr.ts : 1;
	pm.value[PM_STATION] = 0;
	pm.value[PM_TG] = v->dmr.target_private || v->dmr.target_id == 0 ? 9 : v->dmr.target_id;
	pm.value[PM_SOURCE] = v->dmr.own_id;
	pm.mode = 0;
	pm_editing = false;
}
static void pm_load_heard(const ui_recent_t *r)
{
	pm_defaults();
	pm.value[PM_HZ] = r->rx_hz ? r->rx_hz : pm.value[PM_HZ];
	pm.value[PM_CC] = r->cc <= 15 ? r->cc : 1;
	pm.value[PM_TS] = r->ts ? r->ts : 1;
	pm.value[PM_STATION] = r->src;
	if (r->group && r->dst) pm.value[PM_TG] = r->dst;
}
static bool pm_frequency_ok(uint32_t hz)
{
	for (uint8_t i = 0; i < board_band_count(); i++)
		if (board.bands[i].tx && hz >= board.bands[i].lo_hz && hz <= board.bands[i].hi_hz)
			return !radio_listen_band(hz);
	return false;
}
static bool pm_valid(uint16_t field, uint32_t value)
{
	switch (field) {
	case PM_HZ: return pm_frequency_ok(value);
	case PM_CC: return value <= 15;
	case PM_TS: return value == 1 || value == 2;
	case PM_SOURCE: case PM_STATION: case PM_TG: return value > 0 && value <= 0xffffffu;
	default: return false;
	}
}
static const char *pm_hint(void)
{
	return pm_editing ? "@digits" : "Home edit  P1 back";
}
static const char *pm_title(void) { return "Send settings"; }
static const char *pm_body(void)
{
	if (pm_editing) return "P1/P2 digit; Up/Down change";
	return "Review settings, then Send now";
}
static uint16_t pm_count(void) { return PM_COUNT; }
static void pm_item(uint16_t i, ui_item_t *it)
{
	str_copy(it->label, sizeof it->label, pm_labels[i]);
	sbuf_t b; sb_init(&b, it->value, sizeof it->value);
	if (i <= PM_SOURCE) {
		if (pm_editing && ui_frame()->focus == i) {
			uint32_t place=1; for(uint8_t n=1;n<pm_digits;n++)place*=10u;
			for(uint8_t n=0;n<pm_digits;n++,place/=10u){if(n==pm_cursor)sb_chr(&b,'[');sb_chr(&b,'0'+(pm_typed/place)%10u);if(n==pm_cursor)sb_chr(&b,']');}
			it->flags |= UI_ITEM_EDIT;
		} else if (i == PM_HZ) {
			sb_u32(&b, pm.value[i] / 1000000u, 1); sb_chr(&b, '.');
			sb_u32(&b, pm.value[i] % 1000000u, 6);
		} else if (i == PM_STATION && pm.value[i] == 0) sb_str(&b, "Set ID");
		else sb_u32(&b, pm.value[i], 1);
	} else if (i == PM_PAYLOAD) sb_str(&b, pm_modes[pm.mode]);
	else if(i==PM_FW)sb_str(&b,radio_groan_profile_name(radio_groan_profile_get()));
	else sb_str(&b, "Transmit");
}
static void pm_begin(void) { uint16_t f=ui_frame()->focus; pm_editing=true; pm_typed=pm.value[f]; pm_digits=f==PM_HZ?9:f==PM_CC?2:f==PM_TS?1:8; pm_cursor=0; }
static void pm_select(uint16_t i, bool hold)
{
	(void)hold;
	if (i <= PM_SOURCE) {
		if (!pm_editing) pm_begin();
		else if (!pm_digits) pm_editing = false;
		else if (!pm_valid(i, pm_typed)) ui_toast("Value outside range");
		else if(i==PM_SOURCE && !ui_svc_setting_set(UI_SET_DMR_ID,(int32_t)pm_typed)) ui_toast("Could not save ID");
		else { pm.value[i] = pm_typed; pm_editing = false; }
		ui_dirty(); return;
	}
	if (i == PM_PAYLOAD) { ui_push(SCR_PROMISC_PAYLOAD, 0); return; }
	if(i==PM_FW){ui_push(SCR_PROMISC_VERSION,0);return;}
	for (uint16_t f = 0; f < PM_SOURCE; f++)
		if (!pm_valid(f, pm.value[f])) { ui_frame()->focus = f; ui_toast("Check this setting"); return; }
	if(pm_needs_groan(pm.mode)&&!ui_promisc_require_payload(pm.value[PM_STATION],pm.value[PM_TG],pm.value[PM_CC],pm.value[PM_TS],pm.value[PM_HZ],pm.mode))return;
	pm_stop_scan();
	if (pm.mode == 0) ui_send_meow(pm.value[PM_STATION], pm.value[PM_TG], pm.value[PM_CC], pm.value[PM_TS], pm.value[PM_HZ]);
	else if (pm.mode == 1) ui_send_moan(pm.value[PM_STATION], pm.value[PM_TG], pm.value[PM_CC], pm.value[PM_TS], pm.value[PM_HZ]);
	else if(pm.mode==2) ui_send_moan_data_only(pm.value[PM_STATION], pm.value[PM_TG], pm.value[PM_CC], pm.value[PM_TS], pm.value[PM_HZ]);
	else if(pm.mode>=8)ui_send_qr(pm.value[PM_STATION],pm.value[PM_TG],pm.value[PM_CC],pm.value[PM_TS],pm.value[PM_HZ],pm.mode==9);
	else if(pm.mode>=5)ui_send_cps_uwu(pm.value[PM_STATION],pm.value[PM_TG],pm.value[PM_CC],pm.value[PM_TS],pm.value[PM_HZ],pm.mode-5);
	else if(pm_unlocked[1]) ui_send_groan(pm.value[PM_STATION],pm.value[PM_TG],pm.value[PM_CC],pm.value[PM_TS],pm.value[PM_HZ],pm.mode==4);
	else { pm_unlock(1,pm.mode);return; }
	ui_go_home(); ui_toast("Transmission queued");
}
static bool pm_key(const input_event_t *ev)
{
	if(!pm_editing)return false;
	if(ev->gesture!=GESTURE_PRESS && ev->gesture!=GESTURE_LONG && ev->gesture!=GESTURE_REPEAT)return true;
	if(ev->action==ACT_SELECT)return false;
	if(ev->action==ACT_BACK)pm_cursor=(pm_cursor+pm_digits-1)%pm_digits;
	else if(ev->action==ACT_CONTEXT)pm_cursor=(pm_cursor+1)%pm_digits;
	else if(ev->action==ACT_NAV_UP || ev->action==ACT_NAV_DOWN){
		uint32_t place=1;for(uint8_t n=pm_cursor+1;n<pm_digits;n++)place*=10u;
		uint32_t old=(pm_typed/place)%10u,newdigit=(old+(ev->action==ACT_NAV_UP?1:9))%10u;
		pm_typed=pm_typed-old*place+newdigit*place;
	}
	ui_dirty();return true;
}
static void pm_enter(void) { pm_editing = false; }
static const ui_scr_def_t pm_screen = {
	.name="send-settings", .flags=SF_LIST|SF_FIELD|SF_HINT_FN, .hint_fn=pm_hint,
	.title=pm_title, .body=pm_body, .count=pm_count, .item=pm_item, .select=pm_select, .key=pm_key, .enter=pm_enter,
};
static uint16_t payload_count(void) { return 10; }
static const char *payload_title(void) { return "Choose payload"; }
static const char *payload_hint(void) { return "OK choose  Back return"; }
static void payload_item(uint16_t i, ui_item_t *it)
{
	static const char *const detail[] = { "5 clips", "U/data/U", "Freeze", "LED loop", "U/LED/U", "CPS marker", "CPS/freeze", "CPS/LED", "Screen QR", "U/QR/U" };
	str_copy(it->label,sizeof it->label,pm_modes[i]);str_copy(it->value,sizeof it->value,detail[i]);item_num(it,i+1);
}
static void payload_select(uint16_t i,bool hold) { (void)hold;if(pm_needs_groan(i)&&!pm_unlocked[1]){pm_unlock(1,(uint8_t)i);return;}pm.mode=(uint8_t)i;ui_pop();ui_frame()->focus=PM_SEND;ui_dirty(); }
static const ui_scr_def_t payload_screen = {
	.name="send-payload",.flags=SF_LIST|SF_NUMBERED|SF_FIELD|SF_HINT_FN,.hint_fn=payload_hint,
	.title=payload_title,.count=payload_count,.item=payload_item,.select=payload_select,
};
static const char *unlock_title(void) { return pm_unlock_kind ? "Unlock groan" : "Unlock auto moan"; }
static const char *unlock_body(void) { return pm_unlock_kind ? "Type radio_groan_request address in decimal" : "Type radio_moan_request address in decimal"; }
static const char *unlock_hint(void) { return "@password"; }
static uint16_t unlock_count(void) { return 1; }
static void unlock_item(uint16_t i,ui_item_t *it) { (void)i;str_copy(it->label,sizeof it->label,"Address");sbuf_t b;sb_init(&b,it->value,sizeof it->value);if(pm_password_digits)sb_u32(&b,pm_password,1);else sb_str(&b,"Use keypad"); }
static void unlock_select(uint16_t i,bool hold) {
 (void)i;(void)hold;uint32_t expected=(uint32_t)(uintptr_t)(pm_unlock_kind?radio_groan_request:radio_moan_request);
 if(!pm_password_digits||pm_password!=expected){pm_password=0;pm_password_digits=0;ui_toast("Wrong address");return;}
 bool send=pm_auth_send;ui_event_t pending=pm_auth_event;pm_unlocked[pm_unlock_kind]=true;ui_promisc_cancel_auth();ui_pop();
 if(send){ui_go_home();if(pending.promisc.mode>=8)ui_send_qr(pending.id,pending.promisc.tg,pending.promisc.cc,pending.promisc.ts,pending.ms,pending.promisc.mode==9);else if(pending.promisc.mode>=5)ui_send_cps_uwu(pending.id,pending.promisc.tg,pending.promisc.cc,pending.promisc.ts,pending.ms,pending.promisc.mode-5);else ui_send_groan(pending.id,pending.promisc.tg,pending.promisc.cc,pending.promisc.ts,pending.ms,pending.promisc.mode==4);ui_toast("Transmission queued");return;}
 if(pm_unlock_kind){pm.mode=pm_pending_mode;if(ui_frame()->scr==SCR_PROMISC_PAYLOAD)ui_pop();ui_frame()->focus=PM_SEND;}
 else ui_auto_moan_set(true);
 ui_toast("Unlocked until reboot");ui_dirty();
}
static bool unlock_key(const input_event_t *ev) {
 if(ev->gesture!=GESTURE_PRESS)return true;
 if(ev->action==ACT_SELECT)return false;
 if(ev->action>=ACT_DIGIT_0&&ev->action<=ACT_DIGIT_9){uint32_t d=ev->action-ACT_DIGIT_0;if(pm_password_digits<10&&pm_password<=(UINT32_MAX-d)/10u){pm_password=pm_password*10u+d;pm_password_digits++;}}
 else if(ev->action==ACT_BACK){ui_promisc_cancel_auth();ui_pop();ui_toast("Cancelled");return true;}
 else if(ev->action==ACT_CONTEXT){pm_password/=10u;if(pm_password_digits)pm_password_digits--;}
 ui_dirty();return true;
}
static const ui_scr_def_t unlock_screen={.name="sender-unlock",.flags=SF_LIST|SF_FIELD|SF_HINT_FN,.hint_fn=unlock_hint,.title=unlock_title,.body=unlock_body,.count=unlock_count,.item=unlock_item,.select=unlock_select,.key=unlock_key};
void ui_promisc_open_target(uint8_t index) {
 const ui_recent_t *r=ui_recent_get(index);if(!r){ui_toast("No radio selected");return;}
 ui_recent_t chosen=*r;pm_stop_scan();pm_load_heard(&chosen);ui_push(SCR_PROMISC_SEND,0);ui_push(SCR_PROMISC_PAYLOAD,0);
}
static void heard_enter(void)
{
	pm_heard_count=ui_recent_count();
	for(uint8_t i=0;i<pm_heard_count;i++)pm_heard[i]=*ui_recent_get(i);
}
static const char *heard_title(void) { return "Choose heard radio"; }
static const char *heard_body(void) { return pm_heard_count ? "Settings captured when heard" : "No radios heard. Start scan first."; }
static uint16_t heard_count(void) { return pm_heard_count; }
static void heard_item(uint16_t i,ui_item_t *it)
{
	const ui_recent_t *r=&pm_heard[i];sbuf_t b;sb_init(&b,it->label,sizeof it->label);sb_str(&b,"ID ");sb_u32(&b,r->src,1);
	sb_init(&b,it->value,sizeof it->value);sb_str(&b,"CC");sb_u32(&b,r->cc,1);sb_str(&b," TS");sb_u32(&b,r->ts?r->ts:1,1);
}
static void heard_select(uint16_t i,bool hold)
{
	(void)hold;if(i>=pm_heard_count)return;pm_stop_scan();pm_load_heard(&pm_heard[i]);ui_push(SCR_PROMISC_SEND,0);
}
static const ui_scr_def_t heard_screen = {
	.name="sender-heard",.flags=SF_LIST|SF_FIELD|SF_HINT_FN,.hint_fn=payload_hint,.title=heard_title,
	.body=heard_body,.count=heard_count,.item=heard_item,.select=heard_select,.enter=heard_enter,
};
static const char *version_title(void){return "Groan target firmware";}
static const char *version_body(void){return "Match the RECEIVING radio";}
static uint16_t version_count(void){return radio_groan_profile_count();}
static void version_item(uint16_t i,ui_item_t *it){str_copy(it->label,sizeof it->label,radio_groan_profile_name(i));if(i==radio_groan_profile_get())str_copy(it->value,sizeof it->value,"Selected");}
static void version_select(uint16_t i,bool hold){(void)hold;if(radio_groan_profile_set(i)){ui_pop();ui_dirty();}else ui_toast("Wait for transmission");}
static const ui_scr_def_t version_screen={.name="groan-version",.flags=SF_LIST|SF_FIELD,.title=version_title,.body=version_body,.count=version_count,.item=version_item,.select=version_select};
static const char *config_title(void){return "Payload settings";}
static uint16_t config_count(void){return 1;}
static void config_item(uint16_t i,ui_item_t *it){(void)i;str_copy(it->label,sizeof it->label,"Groan firmware");str_copy(it->value,sizeof it->value,radio_groan_profile_name(radio_groan_profile_get()));}
static void config_select(uint16_t i,bool hold){(void)i;(void)hold;ui_push(SCR_PROMISC_VERSION,0);}
static const ui_scr_def_t config_screen={.name="payload-settings",.flags=SF_LIST|SF_FIELD,.title=config_title,.count=config_count,.item=config_item,.select=config_select};
static const char *sender_title(void) { return "PromiscUwU sender"; }
static const char *sender_hint(void) { return "OK choose  Back Home"; }
static uint16_t sender_count(void) { return 7; }
static void sender_item(uint16_t i,ui_item_t *it)
{
	static const char *const labels[]={NULL,"Selected ID","Heard radios","Manual send","Radio settings","Auto moan on scan","Payload settings"};
	str_copy(it->label,sizeof it->label,i==0?(ui_st.scanning?"Stop scan":"Start scan"):labels[i]);item_num(it,i+1);
	sbuf_t b;sb_init(&b,it->value,sizeof it->value);
	if(i==0)sb_str(&b,ui_st.scanning?"Running":"Stopped");
	else if(i==1){const ui_recent_t*r=ui_recent_get(ui_st.meow_sel);if(r)sb_u32(&b,r->src,1);else sb_str(&b,"None yet");}
	else if(i==2)sb_u32(&b,ui_recent_count(),1);
	else if(i==5)sb_str(&b,ui_auto_moan_get()?"ON":"OFF");
}
static void sender_select(uint16_t i,bool hold)
{
	(void)hold;
	if(i==0){
		if(ui_st.scanning)pm_stop_scan();
		else ui_promisc_scan(true);
		ui_dirty();return;
	}
	if(i==1){const ui_recent_t*r=ui_recent_get(ui_st.meow_sel);if(!r){ui_toast("No radio selected");return;}pm_stop_scan();pm_load_heard(r);ui_push(SCR_PROMISC_SEND,0);}
	else if(i==2)ui_push(SCR_PROMISC_HEARD,0);
	else if(i==3){pm_stop_scan();pm_defaults();ui_push(SCR_PROMISC_SEND,0);}
	else if(i==4)ui_push(SCR_SETTINGS,0);
	else if(i==6)ui_push(SCR_PROMISC_CONFIG,0);
	else {if(!ui_auto_moan_get()&&!pm_unlocked[0])pm_unlock(0,0);else ui_auto_moan_set(!ui_auto_moan_get());ui_dirty();}
}
static const ui_scr_def_t sender_screen = {
	.name="sender",.flags=SF_LIST|SF_NUMBERED|SF_FIELD|SF_HINT_FN,.hint_fn=sender_hint,.title=sender_title,
	.count=sender_count,.item=sender_item,.select=sender_select,
};
#endif
