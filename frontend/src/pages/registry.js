// Page name (first argument to aose.web.spa.page) → component.
import Index from './Index.svelte';
import Settings from './Settings.svelte';
import Sheet from './Sheet.svelte';
import Wizard from './Wizard.svelte';
import Welcome from './Welcome.svelte';
import CampaignIndex from './campaigns/Index.svelte';
import CampaignActivity from './campaigns/Activity.svelte';
import CampaignReceipt from './campaigns/Receipt.svelte';
import CampaignJoin from './campaigns/Join.svelte';
import CampaignRoster from './campaigns/Roster.svelte';
import CampaignRules from './campaigns/Rules.svelte';
import CampaignInvitation from './campaigns/Invitation.svelte';
import CampaignLeave from './campaigns/Leave.svelte';
import CampaignCharacter from './campaigns/Character.svelte';
import CampaignAwardSelect from './campaigns/AwardSelect.svelte';
import CampaignAwardAllocate from './campaigns/AwardAllocate.svelte';
import CampaignPreview from './campaigns/Preview.svelte';
import CampaignError from './campaigns/Error.svelte';

export const pages = {
  index: Index,
  settings: Settings,
  sheet: Sheet,
  wizard: Wizard,
  welcome: Welcome,
  'campaigns/index': CampaignIndex,
  'campaigns/activity': CampaignActivity,
  'campaigns/receipt': CampaignReceipt,
  'campaigns/join': CampaignJoin,
  'campaigns/roster': CampaignRoster,
  'campaigns/rules': CampaignRules,
  'campaigns/invitation': CampaignInvitation,
  'campaigns/leave': CampaignLeave,
  'campaigns/character': CampaignCharacter,
  'campaigns/award_select': CampaignAwardSelect,
  'campaigns/award_allocate': CampaignAwardAllocate,
  'campaigns/preview': CampaignPreview,
  'campaigns/error': CampaignError,
};
