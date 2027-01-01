import w220 from "./brand/el-dorado-220.webp";
import w440 from "./brand/el-dorado-440.webp";
import w880 from "./brand/el-dorado-880.webp";

/** The company's logo: El Dorado, The Golden One (the owner's picture, 1 Jan 2027). It fills the place it stands in;
 *  `width` is that place's width in pixels, so the browser loads the copy that is sharp on this screen. */
export default function Logo({ width }: { width: number }) {
  return (
    <img
      className="logo"
      src={w440.src}
      srcSet={`${w220.src} 220w, ${w440.src} 440w, ${w880.src} 880w`}
      sizes={`${width}px`}
      width={w440.width}
      height={w440.height}
      alt="El Dorado, The Golden One"
    />
  );
}
