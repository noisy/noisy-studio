<script setup lang="ts">
import AvatarSetPicker from './AvatarSetPicker.vue';
import Bubble from './Bubble.vue';
import ThemeEditor from './ThemeEditor.vue';
import ThemePicker from './ThemePicker.vue';
</script>
<template>
  <section class="appearance-settings">
    <ThemePicker />
    <div class="theme-layout">
      <ThemeEditor />
      <aside class="preview" aria-label="Live conversation preview">
        <div class="preview-heading"><span>Conversation preview</span><span>Live preview</span></div>
        <div class="conversation">
          <Bubble side="left" accent="amber" who="YOU" text="Can you fix the search and run the tests?" status-kind="done" status-label="delivered" time="2m" detail="STT 0.9 s" cost="$0.0004" />
          <Bubble side="right" accent="violet" who="Agent" voice="lux" text="Both tests pass. The fix is ready for review." status-kind="spoken" status-label="spoken" time="1m" detail="TTS 1.2 s · 4.1 s audio" cost="$0.0031" replayable />
          <Bubble side="left" accent="amber" who="You" text="Perfect. Let's ship it." status-kind="off" status-label="" time="" compact />
        </div>
        <p>The theme applies everywhere at once: this preview is the app itself.</p>
      </aside>
    </div>
    <AvatarSetPicker />
  </section>
</template>
<style scoped>
.appearance-settings { min-width:0; }
.theme-layout { display:grid; grid-template-columns:minmax(260px,1.25fr) minmax(0,2fr); gap:24px; align-items:start; margin:20px 0 24px; }
.preview { background:var(--bg1); border:1px solid var(--line); border-radius:16px; padding:20px; min-width:0; }
.preview-heading { display:flex; justify-content:space-between; gap:12px; font-size:12px; margin-bottom:20px; }
.preview-heading span:last-child { color:var(--muted); font-size:11px; }
.conversation { display:flex; flex-direction:column; gap:14px; max-width:600px; margin:auto; }
p { color:var(--muted); margin-top:20px; font-size:11px; }
@media(max-width:860px) { .theme-layout { grid-template-columns:1fr; } }
</style>
