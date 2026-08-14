#!/bin/bash
U=https://wine-production-2.preview.emergentagent.com
T=test_session_vigneron_2026
A=(-H "Authorization: Bearer $T" -H "Content-Type: application/json")
jq() { python3 -c "import sys,json;d=json.load(sys.stdin);print($1)"; }

PID=$(curl -s -X POST "$U/api/parcelles" "${A[@]}" -d '{"nom":"Les Graves","cepage":"Merlot","surface_ha":1.8,"millesime":2026}' | jq "d['id']")
C1=$(curl -s -X POST "$U/api/cuves" "${A[@]}" -d '{"nom":"Cuve A","capacite_hl":60,"materiau":"inox"}' | jq "d['id']")
C2=$(curl -s -X POST "$U/api/cuves" "${A[@]}" -d '{"nom":"Cuve B","capacite_hl":60,"materiau":"beton"}' | jq "d['id']")
echo "P=$PID C1=$C1 C2=$C2"

echo "-- relevé sur cuve vide (attendu 400)"
curl -s -X POST "$U/api/releves" "${A[@]}" -d "{\"cuve_id\":\"$C1\",\"date\":\"2026-09-18\",\"densite\":1090,\"temperature\":22}"; echo

echo "-- vendange 50 hL dans Cuve A"
V1=$(curl -s -X POST "$U/api/vendanges" "${A[@]}" -d "{\"parcelle_id\":\"$PID\",\"cuve_id\":\"$C1\",\"date\":\"2026-09-18\",\"volume_hl\":50,\"densite_initiale\":1092}")
echo "$V1" | jq "d['vinification_id']"
VIN1=$(echo "$V1" | jq "d['vinification_id']")

for i in 0 1 2 3; do
  D=$((1092 - i*30)); DT=$(python3 -c "import datetime;print((datetime.date(2026,9,18)+datetime.timedelta(days=$i)).isoformat())")
  curl -s -X POST "$U/api/releves" "${A[@]}" -d "{\"cuve_id\":\"$C1\",\"date\":\"$DT\",\"densite\":$D,\"temperature\":26}" > /dev/null
done
curl -s -X POST "$U/api/analyses" "${A[@]}" -d "{\"cuve_id\":\"$C1\",\"date\":\"2026-09-25\",\"tav\":13.2,\"sucres_residuels\":1.5}" > /dev/null

echo "-- soutirage Cuve A -> Cuve B, 1 hL de lies (50 -> 49)"
curl -s -X POST "$U/api/operations" "${A[@]}" -d "{\"cuve_id\":\"$C1\",\"date\":\"2026-10-05\",\"type\":\"soutirage\",\"perte_lies_hl\":1,\"cuve_destination_id\":\"$C2\"}" | jq "(d['volume_transfere_hl'], d['cuve_destination_id'])"; echo

echo "-- volumes après soutirage"
curl -s "$U/api/cuves" -H "Authorization: Bearer $T" | python3 -c "
import sys,json
for c in json.load(sys.stdin): print(c['nom'], c['statut'], c['volume_hl'], 'vinif=', c['vinification_id'], 'releves=', c['nb_releves'])"

echo "-- détail Cuve B (doit contenir les 4 relevés et l'analyse du cycle)"
curl -s "$U/api/cuves/$C2" -H "Authorization: Bearer $T" | python3 -c "
import sys,json;d=json.load(sys.stdin)
print('releves',len(d['releves']),'analyses',len(d['analyses']),'ops',len(d['operations']),'tav',d['tav_estime'])
print('parcours',[p['cuve_nom'] for p in d['vinification']['parcours']])"

echo "-- mise en bouteille depuis Cuve B (6533 bt)"
curl -s -X POST "$U/api/embouteillages" "${A[@]}" -d "{\"cuve_id\":\"$C2\",\"date\":\"2027-04-01\",\"nb_bouteilles\":6533,\"format_l\":0.75,\"lot\":\"L2026-01\"}" | jq "d['volume_hl']"

echo "-- nouvelle vendange 2027 dans Cuve B (nouveau cycle)"
P27=$(curl -s -X POST "$U/api/parcelles" "${A[@]}" -d '{"nom":"Les Graves","cepage":"Merlot","surface_ha":1.8,"millesime":2027}' | jq "d['id']")
V2=$(curl -s -X POST "$U/api/vendanges" "${A[@]}" -d "{\"parcelle_id\":\"$P27\",\"cuve_id\":\"$C2\",\"date\":\"2027-09-15\",\"volume_hl\":40,\"densite_initiale\":1088,\"millesime\":2027}")
VIN2=$(echo "$V2" | jq "d['vinification_id']")
echo "VIN1=$VIN1 VIN2=$VIN2"
curl -s -X POST "$U/api/releves" "${A[@]}" -d "{\"cuve_id\":\"$C2\",\"date\":\"2027-09-16\",\"densite\":1080,\"temperature\":25}" > /dev/null

echo "-- détail Cuve B nouveau cycle : ne doit contenir QUE 1 relevé, 0 analyse"
curl -s "$U/api/cuves/$C2" -H "Authorization: Bearer $T" | python3 -c "
import sys,json;d=json.load(sys.stdin)
print('releves',len(d['releves']),'analyses',len(d['analyses']),'ops',len(d['operations']),'histo',len(d['historique_vinifications']))
print('cycle courant', d['vinification']['id'], d['vinification']['millesime'])"

echo "-- historique complet des vinifications"
curl -s "$U/api/vinifications" -H "Authorization: Bearer $T" | python3 -c "
import sys,json
for v in json.load(sys.stdin): print(v['nom'],'|',v['millesime'],'| cloturee=',v['cloturee'],'| vol=',v['volume_hl'])"

echo "-- détail vinification archivée (VIN1)"
curl -s "$U/api/vinifications/$VIN1" -H "Authorization: Bearer $T" | python3 -c "
import sys,json;d=json.load(sys.stdin)
print('releves',len(d['releves']),'analyses',len(d['analyses']),'ops',len(d['operations']),'emb',len(d['embouteillages']))"
