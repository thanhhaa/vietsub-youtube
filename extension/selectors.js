/*
 * Mọi selector DOM / class của player YouTube dùng trong extension (design D15).
 * YouTube đổi DOM → chỉ sửa file này.
 */
(function (root) {
  "use strict";
  root.VietsubSelectors = Object.freeze({
    /** Khung player; overlay chèn vào trong để vẫn hiện khi toàn màn hình. */
    player: "#movie_player",
    /** Phần tử video chính trong player. */
    video: "video.html5-main-video",
    /** Nhóm nút bên phải thanh điều khiển; nút Vietsub chèn vào đầu nhóm. */
    rightControls: ".ytp-right-controls",
    /** Class của player khi đang chiếu quảng cáo. */
    adShowingClass: "ad-showing",
    /** Class của player khi thanh điều khiển đang ẩn (dùng để hạ phụ đề xuống). */
    autohideClass: "ytp-autohide",
    /** Vùng hiển thị phụ đề gốc của YouTube (bị ẩn dưới class vietsub-hide-native). */
    nativeCaptions: ".ytp-caption-window-container",
  });
})(typeof self !== "undefined" ? self : this);
