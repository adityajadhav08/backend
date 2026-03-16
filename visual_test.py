import cv2
from ultralytics import YOLO

# --- Load your trained YOLO model ---
model = YOLO("best.pt")  # or "yolov5nu.pt" if that’s the file name

# --- Define the 4 video feeds ---
video_feeds = {
    "Lane 1 - North": "traffic_videos/4.mp4",
    "Lane 2 - East": "traffic_videos/dhaka_traffic.mp4",
    "Lane 3 - South": "traffic_videos/road_trafifc.mp4",
    "Lane 4 - West": "traffic_videos/british_highway_traffic.mp4",
}

# --- Open a VideoCapture object for each feed ---
caps = {}
for lane_name, video_path in video_feeds.items():
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f" Could not open video for {lane_name}: {video_path}")
    else:
        caps[lane_name] = cap

print(f"✅ Loaded {len(caps)} video streams.")

# --- Process all feeds simultaneously ---
while True:
    for lane_name, cap in caps.items():
        ret, frame = cap.read()
        if not ret:
            # restart the video when it ends
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            continue

        # Run YOLO inference
        results = model(frame, conf=0.25)

        # Annotate detections on the frame
        annotated_frame = results[0].plot()

        # Resize window for better layout
        annotated_frame = cv2.resize(annotated_frame, (640, 360))

        # Show each feed in its own window
        cv2.imshow(lane_name, annotated_frame)

    # Press 'q' to quit all feeds
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# --- Clean up ---
for cap in caps.values():
    cap.release()
cv2.destroyAllWindows()
