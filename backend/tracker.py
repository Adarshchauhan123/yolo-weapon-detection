import numpy as np

class IoUTracker:
    """
    Simple IoU (Intersection over Union) tracker to distinguish between 
    'same old object staying in frame' and 'new object appearing'.
    This fulfills the requirement:
    - Same physical object = one notification
    - Disappears and reappears = new tracked object
    """
    def __init__(self, iou_threshold=0.3, max_lost=15):
        self.iou_threshold = iou_threshold
        self.max_lost = max_lost
        self.tracks = {}  # {track_id: {"box": [x1,y1,x2,y2], "lost": 0, "type": str}}
        self.next_id = 1

    def _calculate_iou(self, boxA, boxB):
        # Determine the coordinates of the intersection rectangle
        xA = max(boxA[0], boxB[0])
        yA = max(boxA[1], boxB[1])
        xB = min(boxA[2], boxB[2])
        yB = min(boxA[3], boxB[3])

        # Compute the area of intersection rectangle
        interArea = max(0, xB - xA) * max(0, yB - yA)

        # Compute the area of both bounding boxes
        boxAArea = (boxA[2] - boxA[0]) * (boxA[3] - boxA[1])
        boxBArea = (boxB[2] - boxB[0]) * (boxB[3] - boxB[1])

        # Compute the intersection over union
        iou = interArea / float(boxAArea + boxBArea - interArea + 1e-6)
        return iou

    def update(self, detections):
        """
        detections: list of dicts {"box": (x1,y1,x2,y2), "type": str, ...}
        Returns the detections augmented with 'track_id' and 'is_new'
        """
        updated_detections = []
        unmatched_detections = list(range(len(detections)))
        unmatched_tracks = list(self.tracks.keys())

        # Match detections to existing tracks
        for d_idx, det in enumerate(detections):
            best_iou = 0
            best_track_id = None
            
            for t_id in list(self.tracks.keys()):
                iou = self._calculate_iou(det["box"], self.tracks[t_id]["box"])
                if iou > best_iou and self.tracks[t_id]["type"] == det["type"]:
                    best_iou = iou
                    best_track_id = t_id

            if best_iou >= self.iou_threshold:
                # Matched
                self.tracks[best_track_id]["box"] = det["box"]
                self.tracks[best_track_id]["lost"] = 0
                
                det["track_id"] = best_track_id
                det["is_new"] = False
                updated_detections.append(det)
                
                if d_idx in unmatched_detections: unmatched_detections.remove(d_idx)
                if best_track_id in unmatched_tracks: unmatched_tracks.remove(best_track_id)

        # Create new tracks for unmatched detections
        for d_idx in unmatched_detections:
            det = detections[d_idx]
            track_id = self.next_id
            self.next_id += 1
            
            self.tracks[track_id] = {
                "box": det["box"],
                "lost": 0,
                "type": det["type"]
            }
            det["track_id"] = track_id
            det["is_new"] = True
            updated_detections.append(det)

        # Increment lost count for unmatched tracks, remove stale ones
        for t_id in unmatched_tracks:
            self.tracks[t_id]["lost"] += 1
            if self.tracks[t_id]["lost"] > self.max_lost:
                del self.tracks[t_id]

        return updated_detections
