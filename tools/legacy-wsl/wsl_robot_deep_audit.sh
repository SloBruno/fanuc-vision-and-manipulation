#!/usr/bin/env bash
set +e
root="$1"
printf '=== REPO STATUS ===\n'
git -C "$root" status --short --branch 2>/dev/null
git -C "$root" log -8 --date=short --pretty=format:'%h %ad %s' 2>/dev/null
printf '\n=== FILE TREE ===\n'
find "$root" -maxdepth 4 -type f 2>/dev/null | grep -Ev '/(.git|build|devel|logs|__pycache__|site-packages)/' | sort | head -600
printf '=== DOCS ===\n'
find "$root" -maxdepth 4 -type f \( -iname 'readme*' -o -iname '*.md' -o -iname '*.txt' \) -print0 2>/dev/null | xargs -0 -r grep -HnE 'FANUC|Inspire|robot|launch|usage|IP|port|DDS|485|gesture|MoveIt|ROS' 2>/dev/null | head -500
printf '=== ENTRYPOINTS/CONFIG REFERENCES ===\n'
grep -RniE --include='*.py' --include='*.launch' --include='*.yaml' --include='*.xml' --include='*.sh' --include='*.cpp' '([0-9]{1,3}\.){3}[0-9]{1,3}|rospy|roslaunch|MoveGroup|move_group|FollowJointTrajectory|SimpleActionClient|Publisher|Subscriber|socket|port|DDS|inspire|fanuc|gesture|position|speed|force|angle|topic|channel' "$root" 2>/dev/null | grep -Ev '/(.git|build|devel|logs|__pycache__|site-packages)/' | head -1200
