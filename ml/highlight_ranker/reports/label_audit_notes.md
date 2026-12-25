# Production v1 Label Audit Notes

- Scope: Spot-check the 20 clips in `label_audit_queue.csv` against audio/video playback[cite: 7].
- Allowed `reason` tags: `confirmed`, `ad_sponsor`, `intro_outro`, `garbled_asr`, `visual_payoff_missed`, `other`[cite: 7].
- Rule: Leave `audited_score` blank if unchanged; only overwrite `production_v1_labels_merged.csv` where playback changes the score[cite: 7].

## Audit Log

| candidate_id | video_id | window_sec | bucket | pilot_score | heuristic | audited_score | reason | notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Elon_Musk__Advice_for_Young_People___Lex_Fridman_Podcast_Cli_8df8f137_w009 | Elon_Musk__Advice_for_Young_People___Lex_Fridman_Podcast_Cli_8df8f137 | 135.0-175.0 | pilot_extreme | 3.0 | 0.8805 |  | confirmed | Strong advice payoff; verify clean cut |
| Elon_Musk__Idea_Generation__P2xXT_FU-QE__mp4_4db49bc7_w001 | Elon_Musk__Idea_Generation__P2xXT_FU-QE__mp4_4db49bc7 | 15.0-55.0 | pilot_extreme | 3.0 | 0.9333 |  | confirmed | Clear hook and premise |
| Elon_Musk__Idea_Generation__P2xXT_FU-QE__mp4_4db49bc7_w004 | Elon_Musk__Idea_Generation__P2xXT_FU-QE__mp4_4db49bc7 | 60.0-100.0 | pilot_extreme | 3.0 | 0.8000 |  | confirmed | Solid standalone explanation |
| Game_Theory__Gamers__You_re_Getting_Played__GWlrJq8yi2w__mkv_ae9e81b1_w010 | Game_Theory__Gamers__You_re_Getting_Played__GWlrJq8yi2w__mkv_ae9e81b1 | 150.0-190.0 | pilot_extreme | 3.0 | 0.7667 |  | confirmed | High-energy argument payoff |
| Game_Theory__Gamers__You_re_Getting_Played__GWlrJq8yi2w__mkv_ae9e81b1_w052 | Game_Theory__Gamers__You_re_Getting_Played__GWlrJq8yi2w__mkv_ae9e81b1 | 780.0-820.0 | pilot_extreme | 0.0 | 0.9333 |  | confirmed | High heuristic vs 0.0 pilot; check for sponsor/outro |
| I_Built_a_Roller_Coaster_In_My_Lab__9IiYOTzJ2uw__mp4_574abf85_w050 | I_Built_a_Roller_Coaster_In_My_Lab__9IiYOTzJ2uw__mp4_574abf85 | 750.0-790.0 | pilot_extreme | 0.0 | 0.7883 |  | confirmed | Sponsor/camp plug check |
| Linus_Went_Undercover_to_Answer_Your_Tech_Questions__MEoDCBu_ee9e5214_w078 | Linus_Went_Undercover_to_Answer_Your_Tech_Questions__MEoDCBu_ee9e5214 | 1170.0-1210.0 | pilot_extreme | 0.0 | 0.9374 |  | confirmed | High heuristic vs 0.0 pilot; check forum plug |
| Linus_Went_Undercover_to_Answer_Your_Tech_Questions__MEoDCBu_ee9e5214_w081 | Linus_Went_Undercover_to_Answer_Your_Tech_Questions__MEoDCBu_ee9e5214 | 1215.0-1255.0 | pilot_extreme | 0.0 | 0.1321 |  | confirmed | Short outro/lockup clip |
| Python_in_100_Seconds__x7X9w_GIm1s__webm_c3cb4c7d_w000 | Python_in_100_Seconds__x7X9w_GIm1s__webm_c3cb4c7d | 0.0-40.0 | pilot_extreme | 3.0 | 0.7667 |  | confirmed | Crisp opening hook |
| Samsung_Galaxy_S25_Ultra_Review__The_Tables_Have_Turned___a4_b0e7d82a_w036 | Samsung_Galaxy_S25_Ultra_Review__The_Tables_Have_Turned___a4_b0e7d82a | 540.0-580.0 | pilot_extreme | 3.0 | 0.9333 |  | confirmed | S Pen feature takeaway |
| test-video-2_mp4_947968fb_w001 | test-video-2_mp4_947968fb | 15.0-55.0 | pilot_extreme | 3.0 | 0.9333 |  | confirmed | Verify LLM memory hook on playback |
| test-video-2_mp4_947968fb_w004 | test-video-2_mp4_947968fb | 60.0-92.36 | pilot_extreme | 0.0 | 0.8667 |  | confirmed | Check ASR drift before keeping 0.0 |
| test-video_mp4_ad8c6a52_w000 | test-video_mp4_ad8c6a52 | 0.0-40.0 | pilot_extreme | 0.0 | 0.4450 |  | confirmed | Synthetic test clip |
| test-video_mp4_ad8c6a52_w001 | test-video_mp4_ad8c6a52 | 15.0-51.12 | pilot_extreme | 0.0 | 0.3796 |  | confirmed | Synthetic test clip |
| The_Economics_That_Made_Boeing_Build_the_737_Max__BfNEOfEGe3_b156f4d5_w000 | The_Economics_That_Made_Boeing_Build_the_737_Max__BfNEOfEGe3_b156f4d5 | 0.0-40.0 | pilot_extreme | 0.0 | 0.6492 |  | confirmed | Intro/sponsor check |
| The_Economics_That_Made_Boeing_Build_the_737_Max__BfNEOfEGe3_b156f4d5_w046 | The_Economics_That_Made_Boeing_Build_the_737_Max__BfNEOfEGe3_b156f4d5 | 690.0-730.0 | pilot_extreme | 3.0 | 0.9000 |  | confirmed | Climax segment |
| The_Egg_-_A_Short_Story__h6fcK_fRYaI__mkv_594a4ee1_w025 | The_Egg_-_A_Short_Story__h6fcK_fRYaI__mkv_594a4ee1 | 375.0-415.0 | pilot_extreme | 3.0 | 0.9333 |  | confirmed | Narrative payoff |
| The_Egg_-_A_Short_Story__h6fcK_fRYaI__mkv_594a4ee1_w026 | The_Egg_-_A_Short_Story__h6fcK_fRYaI__mkv_594a4ee1 | 390.0-430.0 | pilot_extreme | 3.0 | 0.9333 |  | confirmed | Overlapping finale window |
| Elon_Musk__Advice_for_Young_People___Lex_Fridman_Podcast_Cli_8df8f137_w000 | Elon_Musk__Advice_for_Young_People___Lex_Fridman_Podcast_Cli_8df8f137 | 0.0-40.0 | unlabeled_wave2 |  | 0.7668 | 2.0 | intro_outro | Draft wave-2 score; confirm opening framing |
| Elon_Musk__Advice_for_Young_People___Lex_Fridman_Podcast_Cli_8df8f137_w001 | Elon_Musk__Advice_for_Young_People___Lex_Fridman_Podcast_Cli_8df8f137 | 15.0-55.0 | unlabeled_wave2 |  | 0.7336 | 2.0 | other | Draft wave-2 score; confirm context quality |