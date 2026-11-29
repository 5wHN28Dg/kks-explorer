## Who may set which equipment field (the user, 2026-11-29: members had swapped descriptions for "how to find it"
## notes). Behind the release switch `admin-fields` (the UI and UX policy's 8.5): off, everyone may propose every
## field, as before. On, only an admin or the manager changes the custom fields "Description" and "Valve type": a
## member's change to them is refused when it is sent, and a member's proposal that would change them can't be
## approved (only rejected). No entry or replay rule changes: an admin's approve still applies whatever it approves
## (PROTOCOL-v2 §11); the rule is the API's.
##
## The core reads no environment: each platform hands it the switches that are on (`setCoreUx`) at start, the same
## names its own UI reads (KKS_UX on the desktop and the server, Android's Ux).

from model import DescriptionKey, ValveTypeKey

const
  AdminFieldsSwitch* = "admin-fields"
  CoreUxOn*: seq[string] = @["admin-fields"]
    ## the core's switched changes a release has turned on (admin-fields: the owner's standing pre-approval of owner
    ## checks, 2026-11-29); "-name" in the platform's switches turns one off again (tests of the earlier behaviour, or
    ## going back without a release)
  AdminFieldKeys* = [DescriptionKey, ValveTypeKey]
    ## the equipment custom fields only an admin or the manager sets while the switch is on
  AdminFieldsWhy* = "Only an admin or the manager can change descriptions and valve types. " &
                    "To say how to find it, use the field How to find it; anything else, Notes."
    ## a member's refusal (403), and the line the panels show members instead of Confirm and Edit
  AdminFieldsApproveWhy* = "Members can no longer change descriptions and valve types: reject this proposal."
    ## an approve of such a proposal, refused

var adminFieldsSwitched = AdminFieldsSwitch in CoreUxOn

proc setCoreUx*(names: openArray[string]) =
  ## the switches the platform has turned on (KKS_UX=name[,name…], Android's Ux) on top of CoreUxOn; "-name" turns one
  ## off. Names the core doesn't know are ignored
  adminFieldsSwitched = AdminFieldsSwitch in CoreUxOn
  for n in names:
    if n == AdminFieldsSwitch: adminFieldsSwitched = true
  for n in names:
    if n == "-" & AdminFieldsSwitch: adminFieldsSwitched = false

proc adminFieldsOn*(): bool = adminFieldsSwitched

proc staffRole*(role: string): bool = role in ["admin", "manager"]

proc mayEditAdminFields*(role: string): bool =
  ## may a person of this role ("user" = a member, "admin", "manager"; "" = not joined) change the description and the
  ## valve type?
  not adminFieldsOn() or staffRole(role)

proc lockedFieldsFor*(role: string): seq[string] =
  ## the custom fields this role may not change ([] when the switch is off)
  if not mayEditAdminFields(role): @AdminFieldKeys else: @[]
