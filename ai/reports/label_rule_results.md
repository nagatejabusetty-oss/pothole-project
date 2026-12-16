| model | feature set | pothole recall @10% null FA | 95% CI | AUC | bump zones flagged |
|---|---|---|---|---|---|
| press | speed | 0.450 | [0.228, 0.672] | 0.775 | 0.256 |
| press | nospeed | 0.336 | [0.172, 0.514] | 0.749 | 0.327 |
| peak | speed | 0.450 | [0.188, 0.656] | 0.811 | 0.317 |
| peak | nospeed | 0.376 | [0.229, 0.582] | 0.783 | 0.357 |
| baseline | speed | 0.201 | [0.071, 0.407] | 0.625 | 0.266 |
| baseline | nospeed | 0.242 | [0.094, 0.38] | 0.624 | 0.296 |

Pothole events scored: 149 (speed) / 149 (nospeed) of 149; null zones: 274.

Paired difference peak - press (recall):
- speed: -0.061, 95% CI [-0.228, 0.098] -> no clear win
- nospeed: +0.055, 95% CI [-0.132, 0.238] -> no clear win

Decision rule (both feature sets must win): **KEEP press**
